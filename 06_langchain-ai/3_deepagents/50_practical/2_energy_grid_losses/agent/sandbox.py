"""Where the model's code runs: a box with no network, no key and no agent inside.

deepagents gives the model an `execute` tool when the backend is a sandbox
(`BaseSandbox`). A sandbox needs 4 things: `execute`, `upload_files`,
`download_files` and an `id`. BaseSandbox builds ls, read_file, write_file,
edit_file, glob and grep from `execute`, so every file the model touches is
INSIDE the box too.

Two boxes, one interface (SANDBOX_RUNNER picks):
- "container" (the laptop): a Podman or Docker container, `--network none`,
  a read-only root, memory and CPU limits.
- "kubernetes" (the cluster): a Pod of its own, from k8s/sandbox-pod.yaml.
  A NetworkPolicy blocks all its traffic. The agent reaches it through the
  Kubernetes API (`pods/exec`), which a NetworkPolicy does not touch.

Files go in and out as base64 through `exec`. In, `head -c N` reads exactly
N bytes - so the exec stream never has to close its stdin, which the
Kubernetes client cannot do cleanly.
"""

import base64
import os
import shlex
import subprocess
import time
import uuid
from pathlib import Path

from deepagents.backends.protocol import ExecuteResponse, FileDownloadResponse, FileUploadResponse
from deepagents.backends.sandbox import BaseSandbox

IMAGE = os.environ.get("SANDBOX_IMAGE", "localhost/grid-sandbox:1.0")
MAX_OUTPUT = 20_000  # characters of stdout + stderr the model gets back
TIMEOUT = 120        # seconds per command - a loop that never ends must not stop the analysis


class _ExecSandbox(BaseSandbox):
    """Everything except "how do I run one shell command in the box"."""

    name = ""

    def _run(self, command: str, stdin: bytes | None, timeout: int) -> tuple[str, int]:
        raise NotImplementedError

    @property
    def id(self) -> str:
        return self.name

    def execute(self, command: str, *, timeout: int | None = None) -> ExecuteResponse:
        output, code = self._run(f"cd /workspace && {command}", None, timeout or TIMEOUT)
        return ExecuteResponse(output=output[:MAX_OUTPUT], exit_code=code, truncated=len(output) > MAX_OUTPUT)

    def upload_files(self, files: list[tuple[str, bytes]]) -> list[FileUploadResponse]:
        answers = []
        for path, content in files:
            data = base64.b64encode(content)
            quoted = shlex.quote(path)
            output, code = self._run(f"mkdir -p $(dirname {quoted}) && head -c {len(data)} | base64 -d > {quoted}",
                                     data, TIMEOUT)
            answers.append(FileUploadResponse(path=path, error=None if code == 0 else "permission_denied"))
        return answers

    def download_files(self, paths: list[str]) -> list[FileDownloadResponse]:
        answers = []
        for path in paths:
            output, code = self._run(f"base64 {shlex.quote(path)}", None, TIMEOUT)
            if code == 0:
                answers.append(FileDownloadResponse(path=path, content=base64.b64decode(output), error=None))
            else:
                answers.append(FileDownloadResponse(path=path, content=None, error="file_not_found"))
        return answers


class ContainerSandbox(_ExecSandbox):
    """The laptop: one container per analysis."""

    def __init__(self):
        self.cli = os.environ.get("SANDBOX_CLI", "podman")
        self.name = f"grid-sandbox-{uuid.uuid4().hex[:6]}"
        subprocess.run([self.cli, "run", "-d", "--rm", "--name", self.name,
                        "--network", "none",            # no internet, no gateway, no other container
                        "--read-only", "--tmpfs", "/tmp",
                        "--tmpfs", "/workspace:rw,size=200m,mode=1777",
                        "--memory", "1g", "--cpus", "1", "--pids-limit", "256",
                        IMAGE], check=True, capture_output=True)

    def _run(self, command: str, stdin: bytes | None, timeout: int) -> tuple[str, int]:
        try:
            done = subprocess.run([self.cli, "exec", "-i", self.name, "sh", "-c", command],
                                  input=stdin or b"", capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run([self.cli, "exec", self.name, "kill", "-9", "-1"], capture_output=True)  # all but PID 1
            return f"Timed out after {timeout} s.", 124
        return (done.stdout + done.stderr).decode(errors="replace"), done.returncode

    def close(self) -> None:
        subprocess.run([self.cli, "rm", "-f", self.name], capture_output=True)


class PodSandbox(_ExecSandbox):
    """The cluster: one Pod per analysis, owned by the Job's pod, so it goes when the Job goes."""

    def __init__(self):
        import yaml
        from kubernetes import client, config

        config.load_incluster_config()
        self.core = client.CoreV1Api()
        self.namespace = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace").read_text()
        pod = yaml.safe_load(Path(os.environ.get("SANDBOX_TEMPLATE", "/etc/sandbox/sandbox-pod.yaml")).read_text())
        # the Job's pod owns the sandbox: delete the Job (or its pod) and Kubernetes deletes the sandbox
        pod["metadata"]["ownerReferences"] = [{"apiVersion": "v1", "kind": "Pod", "name": os.environ["POD_NAME"],
                                               "uid": os.environ["POD_UID"]}]
        self.name = self.core.create_namespaced_pod(self.namespace, pod).metadata.name
        for _ in range(120):
            status = self.core.read_namespaced_pod(self.name, self.namespace).status
            if status.phase == "Running" and all(c.ready for c in status.container_statuses or []):
                return
            time.sleep(1)
        raise TimeoutError(f"sandbox {self.name} did not start in 120 s")

    def _run(self, command: str, stdin: bytes | None, timeout: int) -> tuple[str, int]:
        from kubernetes.stream import stream

        ws = stream(self.core.connect_get_namespaced_pod_exec, self.name, self.namespace,
                    command=["sh", "-c", command], stdin=stdin is not None, stdout=True, stderr=True,
                    tty=False, _preload_content=False)
        if stdin is not None:
            text = stdin.decode()  # base64 is plain ASCII
            for start in range(0, len(text), 65536):
                ws.write_stdin(text[start:start + 65536])
        output, deadline = [], time.time() + timeout
        while ws.is_open() and time.time() < deadline:
            ws.update(timeout=1)
            if ws.peek_stdout():
                output.append(ws.read_stdout())
            if ws.peek_stderr():
                output.append(ws.read_stderr())
        if ws.is_open():
            ws.close()
            self._run("kill -9 -1", None, 10)  # every process in the box but PID 1
            return "".join(output) + f"\nTimed out after {timeout} s.", 124
        code = ws.returncode
        return "".join(output), 0 if code is None else code

    def close(self) -> None:
        self.core.delete_namespaced_pod(self.name, self.namespace, grace_period_seconds=0)


def open_sandbox() -> _ExecSandbox:
    return PodSandbox() if os.environ.get("SANDBOX_RUNNER") == "kubernetes" else ContainerSandbox()
