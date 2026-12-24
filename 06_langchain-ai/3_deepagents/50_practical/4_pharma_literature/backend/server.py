"""The drug safety team's web server - the API for the UI in ../frontend.

It has no agent and no model inside. A run - one week of literature - is a
Kubernetes Job (jobs.py), started in two ways:
- every Monday by the CronJob (k8s/weekly-check.yaml), which only calls
  POST /api/runs/weekly with its token
- by a person, with the button in the UI (POST /api/runs)

The Job fetches the week's papers from PubMed, the agents screen them, and
it sends each step (/progress) and then the report (/result) back. Each case
in the report goes into the doctor's queue. Nothing leaves the queue without
a person's decision.

    uv run server.py    # http://localhost:8114 - on the laptop the "Job" is a local process

    POST /api/runs            {"start"?}       -> a run for a week (default: the test week)
    POST /api/runs/weekly     X-Cron-Token     -> the CronJob: a run for the last full week
    GET  /api/runs                             -> the latest runs with their progress
    POST /api/runs/{id}/progress               -> the Job reports each step here (token)
    POST /api/runs/{id}/result                 -> the Job sends its report here (token)
    GET  /api/cases                            -> the doctor's queue
    POST /api/cases/{id}/decision              -> {"decision": "confirmed"|"rejected", "doctor", "note"}
"""

import os
import secrets
import socket
from contextlib import asynccontextmanager
from datetime import date, timedelta

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import jobs
import store

POD = socket.gethostname()
# where a Job reaches this server: the Service in the cluster, localhost on the laptop
CALLBACK_URL = os.environ.get("CALLBACK_URL", "http://localhost:8114")
CRON_TOKEN = os.environ.get("CRON_TOKEN", "")   # k8s/secrets.yaml - empty: no weekly runs
TEST_WEEK = "2026-10-12"                        # the week of expected.json


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    yield


app = FastAPI(title="Sněžka Pharma - literature monitoring", lifespan=lifespan)


class NewRun(BaseModel):
    start: str = Field(default=TEST_WEEK, pattern=r"^\d{4}-\d{2}-\d{2}$")


class Progress(BaseModel):
    seconds: float
    event: str | None = None
    assessment: dict | None = None
    grader: list[dict] | None = None


class Decision(BaseModel):
    decision: str = Field(pattern="^(confirmed|rejected)$")
    doctor: str = Field(min_length=2, max_length=80)
    note: str = Field(default="", max_length=1000)


def _start(start: str, trigger: str) -> dict:
    end = (date.fromisoformat(start) + timedelta(days=6)).isoformat()
    run_id = secrets.token_hex(4)
    token = secrets.token_urlsafe(16)
    store.add_run(run_id, [start, end], trigger, token)
    base = f"{CALLBACK_URL}/api/runs/{run_id}"
    job = jobs.start(run_id, {"WEEK": start, "PROGRESS_URL": f"{base}/progress",
                              "RESULT_URL": f"{base}/result", "RESULT_TOKEN": token})
    store.update_run(run_id, job=job)
    return for_the_ui(store.get_run(run_id))


def checked(run_id: str, token: str) -> dict:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, f"No run {run_id}")
    if not secrets.compare_digest(token, run["token"]):  # only the Job we started may answer
        raise HTTPException(403, "Wrong token")
    return run


def for_the_ui(run: dict) -> dict:
    """The Job knows if it runs or failed; only the result says it is done."""
    run.pop("token", None)  # never send the token to the browser
    if run["status"] in ("queued", "running") and run["job"]:
        job = jobs.status(run["job"])
        run["failed_pods"] = job["failed_pods"]
        if job["status"] in ("queued", "running"):
            run["status"] = job["status"]
        elif job["status"] in ("failed", "succeeded", "deleted"):  # ended without a result
            run["status"] = "failed"
            store.update_run(run["id"], status="failed")
    return run


@app.post("/api/runs")
def new_run(body: NewRun):
    return _start(body.start, "a person")


@app.post("/api/runs/weekly")
def weekly_run(x_cron_token: str = Header("")):
    if not CRON_TOKEN or not secrets.compare_digest(x_cron_token, CRON_TOKEN):
        raise HTTPException(403, "Wrong token")
    monday = date.today() - timedelta(days=date.today().weekday() + 7)  # the last full week, Monday to Sunday
    return _start(monday.isoformat(), "the weekly CronJob")


@app.get("/api/runs")
def list_runs():
    return {"runs": [for_the_ui(r) for r in store.latest_runs()], "served_by": POD}


@app.post("/api/runs/{run_id}/progress")
def save_progress(run_id: str, body: Progress, x_result_token: str = Header("")):
    run = checked(run_id, x_result_token)
    progress = run["progress"]
    if run["status"] == "queued":
        store.update_run(run_id, status="running")
    if body.event:
        progress["events"].append({"seconds": body.seconds, "text": body.event})
    if body.assessment:
        progress["assessed"] = [a for a in progress["assessed"] if a["pmid"] != body.assessment["pmid"]] + [body.assessment]
    if body.grader is not None:
        progress["grader"] = body.grader
    store.update_run(run_id, progress=progress)
    return {"saved": True}


@app.post("/api/runs/{run_id}/result")
def save_result(run_id: str, result: dict, x_result_token: str = Header("")):
    if checked(run_id, x_result_token)["status"] == "done":  # the first report wins - a late pod changes nothing
        return {"saved": False}
    store.update_run(run_id, status="done", result=result)
    checks_by_pmid = {c["pmid"]: c for c in result["checks"]["cases"]}
    for case in result["report"]["cases"]:
        pmid = case["pmid"].strip()
        store.add_case(secrets.token_hex(4), run_id, pmid, result["titles"].get(pmid, ""), case, checks_by_pmid.get(case["pmid"], {}))
    return {"saved": True, "cases": len(result["report"]["cases"])}


@app.get("/api/cases")
def list_cases():
    return {"cases": store.cases()}


@app.post("/api/cases/{case_id}/decision")
def decide(case_id: str, body: Decision):
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(404, f"No case {case_id}")
    if case["status"] != "to_review":  # a decision is final - the audit trail keeps the first one
        raise HTTPException(409, f"The case is {case['status']} already, by {case['decided_by']}")
    store.decide(case_id, body.decision, body.doctor, body.note)
    return store.get_case(case_id)


@app.post("/api/admin/reset")
def reset():
    store.clear()
    return {"reset": True}


@app.get("/api/health")
def health():
    store.latest_runs(1)  # fails if the database is gone
    return {"status": "ok", "runner": jobs.RUNNER, "weekly": bool(CRON_TOKEN), "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8114)))
