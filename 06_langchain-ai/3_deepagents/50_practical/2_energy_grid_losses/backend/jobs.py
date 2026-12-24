"""Start the deep agent for one question, and ask how it is doing.

JOB_RUNNER picks how:
- "kubernetes" (set in ../k8s/backend.yaml): one Kubernetes Job per analysis.
  The Job spec is plain YAML (../k8s/agent-job.yaml), mounted into this pod
  from a ConfigMap. This code only adds the analysis to it. The backend's
  ServiceAccount may create, read and delete Jobs - nothing else.
- "local" (the default): ../agent/main.py as a process on the laptop.

Either way the agent gets QUESTION, INPUT_URL (where to fetch the grid
data), PROGRESS_URL, RESULT_URL and RESULT_TOKEN. It sends its analysis to
RESULT_URL and exits. The Job's pod then starts its own sandbox Pod - that
is the agent's business, not the backend's.
"""

import os
import subprocess
from pathlib import Path

RUNNER = os.environ.get("JOB_RUNNER", "local")
TEMPLATE = Path(os.environ.get("JOB_TEMPLATE", "/etc/agent-job/agent-job.yaml"))
AGENT_DIR = Path(__file__).parent.parent / "agent"
LOCAL: dict[str, subprocess.Popen] = {}  # the processes this server started (local mode only)


def _kubernetes():
    from kubernetes import client, config

    config.load_incluster_config()  # the ServiceAccount token that Kubernetes mounts into the pod
    namespace = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace").read_text()
    return client.BatchV1Api(), namespace


def start(analysis_id: str, env: dict[str, str]) -> str:
    if RUNNER != "kubernetes":
        process = subprocess.Popen(["uv", "run", "main.py"], cwd=AGENT_DIR, env={**os.environ, **env},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        name = f"local-{process.pid}"
        LOCAL[name] = process
        return name

    import yaml

    job = yaml.safe_load(TEMPLATE.read_text())  # the same YAML you can `kubectl create -f`
    job["metadata"].setdefault("labels", {})["analysis-id"] = analysis_id
    container = job["spec"]["template"]["spec"]["containers"][0]
    container.setdefault("env", []).extend({"name": k, "value": v} for k, v in env.items())
    batch, namespace = _kubernetes()
    return batch.create_namespaced_job(namespace, job).metadata.name  # generateName adds a suffix


def status(job_name: str) -> dict:
    """queued -> running -> succeeded | failed, plus how many pods failed so far."""
    if RUNNER != "kubernetes":
        process = LOCAL.get(job_name)
        if process is None:
            return {"status": "unknown", "failed_pods": 0}
        code = process.poll()
        return {"status": "running" if code is None else "succeeded" if code == 0 else "failed", "failed_pods": 0}

    from kubernetes.client.exceptions import ApiException

    batch, namespace = _kubernetes()
    try:
        s = batch.read_namespaced_job_status(job_name, namespace).status
    except ApiException as error:
        if error.status == 404:  # ttlSecondsAfterFinished deleted it
            return {"status": "deleted", "failed_pods": 0}
        raise
    finished = {c.type: c.status == "True" for c in (s.conditions or [])}
    if finished.get("Complete"):
        state = "succeeded"
    elif finished.get("Failed"):
        state = "failed"
    elif s.ready:
        state = "running"
    else:
        state = "queued"  # the pod waits for a node, pulls the image, or starts
    return {"status": state, "failed_pods": s.failed or 0}
