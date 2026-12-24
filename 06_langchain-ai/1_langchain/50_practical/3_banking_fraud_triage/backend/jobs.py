"""The "Run triage now" button: start the night run outside its schedule.

JOB_RUNNER picks how:
- "kubernetes" (set in ../k8s/backend.yaml): a Job made from the CronJob's
  template - the same as `kubectl create job --from=cronjob/night-triage`.
  The backend's ServiceAccount may only read that CronJob and create Jobs.
- "local" (the default): night_run.py as a process on the laptop.
"""

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RUNNER = os.environ.get("JOB_RUNNER", "local")
CRONJOB = os.environ.get("CRONJOB_NAME", "night-triage")
LOCAL_RUNS: list[dict] = []  # the processes this server started (local mode only)


def _kubernetes():
    from kubernetes import client, config

    config.load_incluster_config()  # the ServiceAccount token that Kubernetes mounts into the pod
    namespace = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace").read_text()
    return client, client.BatchV1Api(), namespace


def start() -> str:
    if RUNNER != "kubernetes":
        process = subprocess.Popen([sys.executable, "night_run.py"], cwd=Path(__file__).parent)
        name = f"local-{process.pid}"
        LOCAL_RUNS.append({"name": name, "process": process, "started": datetime.now(timezone.utc)})
        return name

    client, batch, namespace = _kubernetes()
    cron = batch.read_namespaced_cron_job(CRONJOB, namespace)
    job = client.V1Job(
        metadata=client.V1ObjectMeta(
            generate_name=f"{CRONJOB}-manual-",  # Kubernetes adds a random suffix
            annotations={"cronjob.kubernetes.io/instantiate": "manual"},
            # owned by the CronJob: it shows up with it, and its history limit cleans it up
            owner_references=[client.V1OwnerReference(
                api_version="batch/v1", kind="CronJob", name=CRONJOB, uid=cron.metadata.uid)],
        ),
        spec=cron.spec.job_template.spec,  # the same pod, env and limits as at 02:00
    )
    return batch.create_namespaced_job(namespace, job).metadata.name


def runs() -> list[dict]:
    if RUNNER != "kubernetes":
        status = {None: "running", 0: "succeeded"}
        return [{"name": r["name"], "started": r["started"].isoformat(),
                 "status": status.get(r["process"].poll(), "failed")} for r in reversed(LOCAL_RUNS)]

    _, batch, namespace = _kubernetes()
    rows = []
    for job in batch.list_namespaced_job(namespace).items:
        owners = job.metadata.owner_references or []
        if not any(o.kind == "CronJob" and o.name == CRONJOB for o in owners):
            continue
        s = job.status
        status = "succeeded" if s.succeeded else "failed" if (s.failed or 0) > job.spec.backoff_limit else "running"
        rows.append({"name": job.metadata.name, "started": job.metadata.creation_timestamp.isoformat(), "status": status})
    return sorted(rows, key=lambda r: r["started"], reverse=True)
