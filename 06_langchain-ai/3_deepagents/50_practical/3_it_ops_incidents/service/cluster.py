"""What the agent can see and do in the cluster - as plain functions that return short text.

The rights come from Kubernetes, not from this file: the ServiceAccount
`sre-agent` (k8s/rbac.yaml) may read in sre-demo and patch ONE Deployment.
On the laptop, the client ASKS to be that ServiceAccount (impersonation), so
your admin kubeconfig gives the agent no more rights than in the cluster.

    In a pod:     the pod's own ServiceAccount token
    On a laptop:  KUBE_CONTEXT (default k3d-langchain-agents), as sre:sre-agent
"""

import os
from datetime import datetime, timezone
from functools import cache

from kubernetes import client, config

AGENT_IDENTITY = "system:serviceaccount:sre:sre-agent"
REVISION = "deployment.kubernetes.io/revision"
CHANGE_CAUSE = "kubernetes.io/change-cause"
WAITING = ("CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "CreateContainerConfigError", "RunContainerError")


@cache
def _api() -> client.ApiClient:
    if os.path.exists("/var/run/secrets/kubernetes.io/serviceaccount/token"):
        config.load_incluster_config()
        return client.ApiClient()
    config.load_kube_config(context=os.environ.get("KUBE_CONTEXT", "k3d-langchain-agents"))
    api = client.ApiClient()
    api.set_default_header("Impersonate-User", AGENT_IDENTITY)
    return api


def core() -> client.CoreV1Api:
    return client.CoreV1Api(_api())


def apps() -> client.AppsV1Api:
    return client.AppsV1Api(_api())


def _age(when) -> str:
    seconds = int((datetime.now(timezone.utc) - when).total_seconds()) if when else 0
    return f"{seconds // 60}m{seconds % 60:02d}s" if seconds >= 60 else f"{seconds}s"


def _revisions(namespace: str, deployment: str) -> dict[str, dict]:
    """pod-template-hash -> {revision, change_cause, template, replicaset} of each ReplicaSet."""
    found = {}
    for rs in apps().list_namespaced_replica_set(namespace).items:
        owners = rs.metadata.owner_references or []
        if not any(o.kind == "Deployment" and o.name == deployment for o in owners):
            continue
        found[rs.metadata.labels.get("pod-template-hash", "")] = {
            "revision": int(rs.metadata.annotations.get(REVISION, 0)),
            "change_cause": rs.metadata.annotations.get(CHANGE_CAUSE, ""),
            "template": rs.spec.template,
            "replicaset": rs.metadata.name,
            "created": rs.metadata.creation_timestamp,
            "ready": rs.status.ready_replicas or 0,
        }
    return found


def _container(template) -> dict:
    c = template.spec.containers[0]
    return {"image": c.image, "env": {e.name: e.value for e in (c.env or [])}, "args": c.args or []}


# --- reading ------------------------------------------------------------------

def deployment_status(namespace: str, name: str) -> str:
    d = apps().read_namespaced_deployment(name, namespace)
    s = d.status
    lines = [f"deployment {name}: revision {d.metadata.annotations.get(REVISION)}, wanted {d.spec.replicas}, "
             f"ready {s.ready_replicas or 0}, up-to-date {s.updated_replicas or 0}, available {s.available_replicas or 0}"]
    for c in s.conditions or []:
        lines.append(f"  condition {c.type}={c.status} ({c.reason}): {c.message}")
    return "\n".join(lines)


def list_pods(namespace: str, app: str) -> str:
    revisions = _revisions(namespace, app)
    lines = []
    for p in core().list_namespaced_pod(namespace, label_selector=f"app={app}").items:
        rev = revisions.get(p.metadata.labels.get("pod-template-hash", ""), {}).get("revision", "?")
        cs = (p.status.container_statuses or [None])[0]
        state, restarts, ready = p.status.phase, 0, False
        if cs:
            restarts, ready = cs.restart_count, cs.ready
            if cs.state.waiting:
                state = cs.state.waiting.reason
        lines.append(f"{p.metadata.name}  revision {rev}  {state}  ready={ready}  restarts={restarts}  age {_age(p.metadata.creation_timestamp)}")
    return "\n".join(lines) or f"no pods with app={app}"


def pod_details(namespace: str, pod: str) -> str:
    p = core().read_namespaced_pod(pod, namespace)
    lines = [f"pod {pod}: phase {p.status.phase}, node {p.spec.node_name}"]
    for cs in p.status.container_statuses or []:
        lines.append(f"  container {cs.name}: image {cs.image}, ready={cs.ready}, restarts={cs.restart_count}")
        if cs.state.waiting:
            lines.append(f"    waiting: {cs.state.waiting.reason} - {(cs.state.waiting.message or '')[:300]}")
        last = cs.last_state.terminated if cs.last_state else None
        if last:
            lines.append(f"    last exit: code {last.exit_code} ({last.reason}) at {last.finished_at}")
    return "\n".join(lines)


def pod_logs(namespace: str, pod: str, previous: bool = False, lines: int = 30) -> str:
    try:
        text = core().read_namespaced_pod_log(pod, namespace, previous=previous, tail_lines=min(lines, 100))
    except client.ApiException as e:
        return f"no logs ({e.status}): {e.body[:300] if isinstance(e.body, str) else e.reason}"
    return text.strip()[-4000:] or "(empty log)"


def events(namespace: str, limit: int = 15) -> str:
    items = sorted(core().list_namespaced_event(namespace).items,
                   key=lambda e: e.last_timestamp or e.event_time or e.metadata.creation_timestamp)
    lines = [f"{_age(e.last_timestamp or e.metadata.creation_timestamp)} ago  {e.type}  {e.reason}  "
             f"{e.involved_object.kind}/{e.involved_object.name}: {(e.message or '')[:200]}"
             + (f" (x{e.count})" if (e.count or 1) > 1 else "") for e in items[-limit:]]
    return "\n".join(lines) or "no events"


def rollout_history(namespace: str, deployment: str) -> str:
    current = apps().read_namespaced_deployment(deployment, namespace).metadata.annotations.get(REVISION)
    lines = []
    for r in sorted(_revisions(namespace, deployment).values(), key=lambda r: r["revision"]):
        c = _container(r["template"])
        mark = "  <- current" if str(r["revision"]) == current else ""
        lines.append(f"revision {r['revision']}: {r['change_cause'] or '(no change-cause)'} | image {c['image']} | "
                     f"ready pods {r['ready']} | {_age(r['created'])} old{mark}")
    return "\n".join(lines)


def revision_diff(namespace: str, deployment: str, from_revision: int, to_revision: int) -> dict:
    """What changed in the pod template between two revisions - code, not the model."""
    by_rev = {r["revision"]: r for r in _revisions(namespace, deployment).values()}
    if from_revision not in by_rev or to_revision not in by_rev:
        return {"error": f"known revisions: {sorted(by_rev)}"}
    a, b = _container(by_rev[from_revision]["template"]), _container(by_rev[to_revision]["template"])
    changes = []
    if a["image"] != b["image"]:
        changes.append({"what": "image", "from": a["image"], "to": b["image"]})
    for key in sorted(set(a["env"]) | set(b["env"])):
        if a["env"].get(key) != b["env"].get(key):
            changes.append({"what": f"env {key}", "from": a["env"].get(key), "to": b["env"].get(key)})
    if a["args"] != b["args"]:
        changes.append({"what": "args", "from": a["args"], "to": b["args"]})
    return {"from": from_revision, "to": to_revision, "changes": changes}


def current_revision(namespace: str, deployment: str) -> int:
    return int(apps().read_namespaced_deployment(deployment, namespace).metadata.annotations.get(REVISION, 0))


def unhealthy_pods(namespace: str, app: str, min_age_s: int = 20) -> list[dict]:
    """For the watcher: pods that are not ready, and wait in a bad state or crashed before.

    A crashing pod is not always in CrashLoopBackOff: between two crashes it is
    Running for a moment. The restart count stays, so it counts too.
    """
    bad = []
    for p in core().list_namespaced_pod(namespace, label_selector=f"app={app}").items:
        if p.metadata.deletion_timestamp:  # a pod that the rollout removes now
            continue
        age = (datetime.now(timezone.utc) - p.metadata.creation_timestamp).total_seconds()
        for cs in p.status.container_statuses or []:
            reason = cs.state.waiting.reason if cs.state.waiting else None
            if cs.ready or age < min_age_s:
                continue
            if reason in WAITING:
                bad.append({"pod": p.metadata.name, "reason": reason})
            elif cs.restart_count >= 2:
                bad.append({"pod": p.metadata.name, "reason": "CrashLoopBackOff"})
    return bad


def healthy(namespace: str, deployment: str) -> bool:
    d = apps().read_namespaced_deployment(deployment, namespace)
    s = d.status
    return (s.updated_replicas or 0) == d.spec.replicas == (s.available_replicas or 0) and not (s.unavailable_replicas or 0)


# --- the one write ------------------------------------------------------------

def rollback(namespace: str, deployment: str, to_revision: int) -> str:
    """`kubectl rollout undo --to-revision`: copy that ReplicaSet's pod template into the Deployment."""
    by_rev = {r["revision"]: r for r in _revisions(namespace, deployment).values()}
    if to_revision not in by_rev:
        return f"error: no revision {to_revision}, known: {sorted(by_rev)}"
    template = _api().sanitize_for_serialization(by_rev[to_revision]["template"])
    template["metadata"]["labels"].pop("pod-template-hash", None)
    cause = f"rollback to revision {to_revision} by the incident agent, approved by a person"
    apps().patch_namespaced_deployment(deployment, namespace, {
        "metadata": {"annotations": {CHANGE_CAUSE: cause}},
        "spec": {"template": template},
    })
    return f"rolled back {deployment} to the template of revision {to_revision}. Kubernetes now rolls out the pods."
