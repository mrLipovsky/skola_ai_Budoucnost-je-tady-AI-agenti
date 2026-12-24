"""The recruiting team's web server - the API for the UI in ../frontend.

It has no graph and no model inside. "Screen the CVs" starts a Kubernetes Job
(jobs.py) for one opening: the Job fetches the CVs, screens them all in
parallel, reports each finished step to /progress, sends the shortlist back to
/result, and exits. The UI asks for the status every few seconds. A web
request never waits for the model.

    uv run server.py    # http://localhost:8102 - on the laptop the "Job" is a local process

    GET  /api/openings                          -> the openings and how many CVs each has
    POST /api/screenings      {"opening_id"}    -> a new screening, its Job starts
    GET  /api/screenings                        -> the latest screenings with their status
    GET  /api/screenings/{id}/input             -> the Job fetches its opening + CVs here (token)
    POST /api/screenings/{id}/progress          -> the Job reports a finished graph step (token)
    POST /api/screenings/{id}/result            -> the Job sends its shortlist here (token)
"""

import os
import secrets
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

import ats
import jobs
import store

POD = socket.gethostname()
# where a Job reaches this server: the Service in the cluster, localhost on the laptop
CALLBACK_URL = os.environ.get("CALLBACK_URL", "http://localhost:8102")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    yield


app = FastAPI(title="Pilsen Robotics - CV screening", lifespan=lifespan)


class NewScreening(BaseModel):
    opening_id: str


def checked(screening_id: str, token: str) -> dict:
    screening = store.get(screening_id)
    if screening is None:
        raise HTTPException(404, f"No screening {screening_id}")
    if not secrets.compare_digest(token, screening["token"]):  # only the Job we started may read or answer
        raise HTTPException(403, "Wrong token")
    return screening


def for_the_ui(screening: dict) -> dict:
    """The Job knows if it runs or failed; only the result says it is done. Names come back here."""
    screening.pop("token", None)  # never send the token to the browser
    if screening["status"] in ("queued", "running") and screening["job"]:
        job = jobs.status(screening["job"])
        screening["failed_pods"] = job["failed_pods"]
        if job["status"] in ("queued", "running"):
            screening["status"] = job["status"]
        elif job["status"] == "failed":
            screening["status"] = "failed"
            store.update(screening["id"], status="failed")
        elif job["status"] in ("succeeded", "deleted"):  # ended without a result: the POST failed
            screening["status"] = "failed"
    if screening["result"]:
        names = ats.names()  # the model ranked anonymous CVs - the recruiter sees the names
        for row in screening["result"]["results"]:
            row["name"] = names.get(row["cv_id"], "?")
    return screening


@app.get("/api/openings")
def openings():
    return {"openings": [{"id": oid, **o, "cvs": len(ats.cvs(oid))} for oid, o in ats.OPENINGS.items()]}


@app.post("/api/screenings")
def new_screening(body: NewScreening):
    if body.opening_id not in ats.OPENINGS:
        raise HTTPException(404, f"No opening {body.opening_id}")
    screening_id = secrets.token_hex(4)
    token = secrets.token_urlsafe(16)
    store.add(screening_id, body.opening_id, token)
    job = jobs.start(screening_id, {
        "OPENING_ID": body.opening_id,
        "INPUT_URL": f"{CALLBACK_URL}/api/screenings/{screening_id}/input",
        "RESULT_URL": f"{CALLBACK_URL}/api/screenings/{screening_id}/result",
        "PROGRESS_URL": f"{CALLBACK_URL}/api/screenings/{screening_id}/progress",
        "RESULT_TOKEN": token,
    })
    store.update(screening_id, job=job)
    return for_the_ui(store.get(screening_id))


@app.get("/api/screenings")
def list_screenings():
    return {"screenings": [for_the_ui(s) for s in store.latest()], "served_by": POD}


@app.get("/api/screenings/{screening_id}/input")
def screening_input(screening_id: str, x_result_token: str = Header("")):
    screening = checked(screening_id, x_result_token)
    # a new pod (the first, or a retry after a crash) starts the graph from the beginning
    store.update(screening_id, status="running", progress={"steps": [], "cvs": [], "screened": []})
    opening_id = screening["opening_id"]
    return {"opening": ats.OPENINGS[opening_id], "cvs": ats.cvs(opening_id)}


@app.post("/api/screenings/{screening_id}/progress")
def save_progress(screening_id: str, step: dict, x_result_token: str = Header("")):
    """One finished step: {"node"}, plus the CV ids after load, plus the CV id after screen_cv."""
    screening = checked(screening_id, x_result_token)
    progress = screening["progress"] or {"steps": [], "cvs": [], "screened": []}
    progress["steps"].append(step["node"])
    progress["cvs"] = step.get("cvs", progress["cvs"])
    if step.get("cv_id"):
        progress["screened"].append(step["cv_id"])
    store.update(screening_id, progress=progress)  # one Job sends its steps one by one - no race
    return {"saved": True}


@app.post("/api/screenings/{screening_id}/result")
def save_result(screening_id: str, result: dict, x_result_token: str = Header("")):
    checked(screening_id, x_result_token)
    store.update(screening_id, status="done", result=result)
    return {"saved": True, "served_by": POD}


@app.post("/api/admin/reset")
def reset():
    store.clear()
    return {"reset": True}


@app.get("/api/health")
def health():
    store.latest(1)  # fails if the database is gone
    return {"status": "ok", "runner": jobs.RUNNER, "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8102)))
