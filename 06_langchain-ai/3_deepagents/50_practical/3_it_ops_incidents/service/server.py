"""The incident service - the alert receiver, the agent, and the API for the UI in ../frontend.

An alert comes in two ways. Both open the same kind of incident:
- POST /api/alerts, in the Alertmanager webhook format (a real Alertmanager can call it)
- the watcher here: every 10 s it looks for pods of checkout that wait in a bad state

Each incident runs in a thread. When the agent asks for the rollback, the run
stops and its state goes to the checkpointer. The person's decision starts
the next step - in this process, or after a restart in the next one.

    uv run server.py    # http://localhost:8113 - the cluster is k3d, as the agent's ServiceAccount

    GET  /api/cluster                        -> checkout now: pods, revisions, healthy
    POST /api/alerts          Alertmanager   -> incidents for its firing alerts
    GET  /api/incidents                      -> the latest incidents, with their steps
    POST /api/incidents/{id}/decision        -> {"approve": true|false, "note": "..."}
    GET  /api/memory                         -> AGENTS.md (the agent's lessons) and RULES.md (the team's rules)
    PUT  /api/memory   {"lessons", "rules"}  -> a person corrects them
    DELETE /api/memory                       -> forget everything (for a demo)
"""

import os
import signal
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import checks
import cluster
import persistence
import runner
import store
from incident import MEMORY_START, RULES_START, IncidentContext, build_agent

NAMESPACE, DEPLOYMENT = "sre-demo", "checkout"
WATCH = os.environ.get("WATCH", "1") == "1"
saver, memory = persistence.open_checkpointer_and_store()
agent = build_agent(memory, saver)
locks: dict[str, threading.Lock] = {}


def _context(incident_id: str) -> IncidentContext:
    return IncidentContext(incident_id=incident_id, namespace=NAMESPACE, deployment=DEPLOYMENT)


def _seconds(incident: dict) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(incident["created"])).total_seconds()


def _work(incident_id: str, step) -> None:
    """One step of one incident, in a thread. The lock: one step at a time per incident."""
    lock = locks.setdefault(incident_id, threading.Lock())
    if not lock.acquire(blocking=False):
        return
    try:
        incident = store.get(incident_id)
        log = lambda text: store.add_step(incident_id, _seconds(incident), text)  # noqa: E731
        outcome = step(_context(incident_id), log)
        calls = (store.get(incident_id)["tool_calls"] or []) + outcome.tool_calls
        if outcome.status == "waiting":
            store.update(incident_id, status="waiting", pending=outcome.pending, tool_calls=calls)
        elif outcome.status == "done":
            result = checks.check(outcome.report, incident["facts"], NAMESPACE, DEPLOYMENT)
            status = "resolved" if result["ok"] else "needs_human"
            store.update(incident_id, status=status, pending=None, report=outcome.report, checks=result, tool_calls=calls)
        else:
            store.update(incident_id, status="failed", pending=None, report={"error": outcome.error}, tool_calls=calls)
    except Exception as e:  # the incident must not stay "investigating" forever
        store.add_step(incident_id, 0, f"error: {e!r}"[:500])
        store.update(incident_id, status="failed")
    finally:
        lock.release()


def open_incident(alert: dict) -> str | None:
    labels = alert.get("labels", {})
    if labels.get("namespace") != NAMESPACE or labels.get("deployment", DEPLOYMENT) != DEPLOYMENT:
        return None  # this agent looks after one app
    fingerprint = f"{NAMESPACE}/{DEPLOYMENT}/{labels.get('alertname', 'unknown')}"
    incident_id = uuid.uuid4().hex[:8]
    facts = checks.snapshot(NAMESPACE, DEPLOYMENT)   # what code sees NOW, before the agent touches anything
    if not store.open_incident(incident_id, fingerprint, alert, facts):
        return None
    text = runner.alert_text(alert)
    threading.Thread(target=_work, args=(incident_id, lambda ctx, log: runner.start(agent, ctx, text, log)), daemon=True).start()
    return incident_id


def watch() -> None:
    while True:
        try:
            bad = cluster.unhealthy_pods(NAMESPACE, DEPLOYMENT, min_age_s=20)
            if bad:
                reasons = ", ".join(sorted({p["reason"] for p in bad}))
                open_incident({"status": "firing", "startsAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "labels": {"alertname": "KubePodNotHealthy", "severity": "warning",
                                          "namespace": NAMESPACE, "deployment": DEPLOYMENT},
                               "annotations": {"summary": f"{len(bad)} pod(s) of {DEPLOYMENT} are not healthy: {reasons}"}})
        except Exception as e:
            print(f"watcher: {e!r}", flush=True)
        time.sleep(10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    runner.ensure_memory(memory)
    # a run that was busy when the last process stopped goes on from its checkpoint
    for incident in store.with_status("investigating"):
        threading.Thread(target=_work, args=(incident["id"], lambda ctx, log: runner.go_on(agent, ctx, log)), daemon=True).start()
    if WATCH:
        threading.Thread(target=watch, daemon=True).start()
    yield


app = FastAPI(title="Krkonoše Outdoor - incidents", lifespan=lifespan)


class Decision(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=500)


class Memory(BaseModel):
    lessons: str = Field(max_length=20_000)   # AGENTS.md - the agent's lessons
    rules: str = Field(max_length=20_000)     # RULES.md - the team's rules


@app.get("/api/health")
def health():
    return {"ok": True, "watching": WATCH}


@app.get("/api/cluster")
def cluster_now():
    return {"healthy": cluster.healthy(NAMESPACE, DEPLOYMENT), "pods": cluster.list_pods(NAMESPACE, DEPLOYMENT),
            "history": cluster.rollout_history(NAMESPACE, DEPLOYMENT)}


@app.post("/api/alerts")
def alerts(payload: dict):
    opened = [open_incident(a) for a in payload.get("alerts", []) if a.get("status", "firing") == "firing"]
    return {"opened": [i for i in opened if i]}


@app.get("/api/incidents")
def incidents():
    return {"incidents": store.latest()}


@app.post("/api/incidents/{incident_id}/decision")
def decision(incident_id: str, body: Decision):
    incident = store.get(incident_id)
    if not incident:
        raise HTTPException(404, "no such incident")
    if incident["status"] != "waiting":
        raise HTTPException(409, f"the incident is {incident['status']}, not waiting for a decision")
    store.update(incident_id, status="investigating", pending=None)
    step = lambda ctx, log: runner.decide(agent, memory, ctx, body.approve, body.note, log)  # noqa: E731
    threading.Thread(target=_work, args=(incident_id, step), daemon=True).start()
    return {"ok": True}


@app.get("/api/memory")
def get_memory():
    return {"lessons": runner.read_memory(memory), "rules": runner.read_rules(memory)}


@app.put("/api/memory")
def put_memory(body: Memory):
    runner.write_memory(memory, body.lessons)
    runner.write_rules(memory, body.rules)
    return {"ok": True}


@app.delete("/api/memory")
def forget():
    runner.write_memory(memory, MEMORY_START)
    runner.write_rules(memory, RULES_START)
    return {"lessons": MEMORY_START, "rules": RULES_START}


if __name__ == "__main__":
    import uvicorn

    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))  # a paused incident waits in the checkpointer, not here
    # the cluster sets PORT=8000 (incidents.yaml); the laptop uses 8113, next to the other examples
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8113")))
