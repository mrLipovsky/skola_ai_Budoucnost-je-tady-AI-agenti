"""What code checks - the cluster is the truth, not the report.

    snapshot()  at the alert: which revision fails, which one worked before, and
                what changed between them (code reads it, before the agent starts)
    check()     after the run: does the report match the snapshot? Is the app healthy?
"""

import cluster


def snapshot(namespace: str, deployment: str) -> dict:
    current = cluster.current_revision(namespace, deployment)
    revisions = {r["revision"]: r for r in cluster._revisions(namespace, deployment).values()}
    # the last good revision: the newest older one that still has ready pods (the rolling update kept them)
    good = max((rev for rev, r in revisions.items() if rev < current and r["ready"] > 0), default=None)
    diff = cluster.revision_diff(namespace, deployment, good, current) if good else {"changes": []}
    whats = [c["what"] for c in diff.get("changes", [])]
    unhealthy = cluster.unhealthy_pods(namespace, deployment, min_age_s=0)
    pull_fails = any(p["reason"] in ("ErrImagePull", "ImagePullBackOff") for p in unhealthy)
    if "image" in whats:
        kind = "bad_image"
    elif pull_fails:  # the release kept the image, and still it cannot be pulled: the node or the registry
        kind = "other"
    else:
        kind = "bad_config" if whats else "other"
    return {"bad_revision": current, "good_revision": good, "changes": diff.get("changes", []), "kind": kind,
            "unhealthy": unhealthy}


def check(report: dict, facts: dict, namespace: str, deployment: str) -> dict:
    def same(name: str, agent, truth) -> dict:
        # None = the agent did not say. That is not a wrong answer, and not a right one.
        return {"agent": agent, "code": truth, "ok": None if agent is None else agent == truth}

    result = {
        "cause_kind": same("cause_kind", report["cause_kind"], facts["kind"]),
        "bad_revision": same("bad_revision", report.get("bad_revision"), facts["bad_revision"]),
        "good_revision": same("good_revision", report.get("good_revision"), facts["good_revision"]),
        "healthy_now": cluster.healthy(namespace, deployment),
    }
    result["ok"] = all(v["ok"] is not False for v in result.values() if isinstance(v, dict)) and result["healthy_now"]
    return result
