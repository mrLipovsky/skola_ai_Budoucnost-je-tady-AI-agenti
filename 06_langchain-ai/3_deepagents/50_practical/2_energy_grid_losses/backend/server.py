"""Grid operations' web server - the API for the UI in ../frontend.

It has no agent, no model and no Python sandbox inside. "Ask" starts a
Kubernetes Job (jobs.py). The Job fetches the grid data, starts its own
sandbox Pod, lets the agent write and run Python there, and sends each step
(/progress) and then the analysis with its charts (/result) back. The UI
asks for the status every few seconds.

    uv run server.py    # http://localhost:8112 - on the laptop the "Job" is a local process

    GET  /api/questions                        -> questions to start with
    GET  /api/data                             -> the data files and their size
    POST /api/analyses        {"question"}     -> a new analysis, its Job starts
    GET  /api/analyses                         -> the latest analyses with their progress
    GET  /api/analyses/{id}/input              -> the Job fetches the data here (token)
    POST /api/analyses/{id}/progress           -> the Job reports each step here (token)
    POST /api/analyses/{id}/result             -> the Job sends its analysis here (token)
"""

import base64
import os
import secrets
import socket
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import jobs
import store

POD = socket.gethostname()
DATA = Path(__file__).parent / "data"
# where a Job reaches this server: the Service in the cluster, localhost on the laptop
CALLBACK_URL = os.environ.get("CALLBACK_URL", "http://localhost:8112")
QUESTIONS = [
    "Why were the losses in district D4 higher in October 2026 than in the months before?",
    "Did the cold week at the end of October raise the losses in every district? By how much?",
    "Which transformer in D4 had the most missing readings in 2026, and since when?",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    yield


app = FastAPI(title="Beskydy Grid - loss analysis", lifespan=lifespan)


class NewAnalysis(BaseModel):
    question: str = Field(min_length=10, max_length=500)


class Progress(BaseModel):
    seconds: float
    event: str | None = None
    todos: list[dict] | None = None


def checked(analysis_id: str, token: str) -> dict:
    analysis = store.get(analysis_id)
    if analysis is None:
        raise HTTPException(404, f"No analysis {analysis_id}")
    if not secrets.compare_digest(token, analysis["token"]):  # only the Job we started may read or answer
        raise HTTPException(403, "Wrong token")
    return analysis


def for_the_ui(analysis: dict) -> dict:
    """The Job knows if it runs or failed; only the result says it is done."""
    analysis.pop("token", None)  # never send the token to the browser
    if analysis["status"] in ("queued", "running") and analysis["job"]:
        job = jobs.status(analysis["job"])
        analysis["failed_pods"] = job["failed_pods"]
        if job["status"] in ("queued", "running"):
            analysis["status"] = job["status"]
        elif job["status"] == "failed":
            analysis["status"] = "failed"
            store.update(analysis["id"], status="failed")
        elif job["status"] in ("succeeded", "deleted"):  # ended without a result: the POST failed
            analysis["status"] = "failed"
    return analysis


@app.get("/api/questions")
def questions():
    return {"questions": QUESTIONS}


@app.get("/api/data")
def data_files():
    return {"files": [{"name": p.name, "kb": p.stat().st_size // 1024, "rows": sum(1 for _ in p.open()) - 1}
                      for p in sorted(DATA.glob("*.csv"))]}


@app.post("/api/analyses")
def new_analysis(body: NewAnalysis):
    analysis_id = secrets.token_hex(4)
    token = secrets.token_urlsafe(16)
    store.add(analysis_id, body.question, token)
    base = f"{CALLBACK_URL}/api/analyses/{analysis_id}"
    job = jobs.start(analysis_id, {
        "QUESTION": body.question,
        "INPUT_URL": f"{base}/input",
        "PROGRESS_URL": f"{base}/progress",
        "RESULT_URL": f"{base}/result",
        "RESULT_TOKEN": token,
    })
    store.update(analysis_id, job=job)
    return for_the_ui(store.get(analysis_id))


@app.get("/api/analyses")
def list_analyses():
    return {"analyses": [for_the_ui(a) for a in store.latest()], "served_by": POD}


@app.get("/api/analyses/{analysis_id}/input")
def analysis_input(analysis_id: str, x_result_token: str = Header("")):
    checked(analysis_id, x_result_token)
    # a new pod after a crash starts again from zero: forget the old progress
    store.update(analysis_id, status="running", progress=store.EMPTY)
    return {"files": {p.name: base64.b64encode(p.read_bytes()).decode() for p in sorted(DATA.glob("*.csv"))}}


@app.post("/api/analyses/{analysis_id}/progress")
def save_progress(analysis_id: str, body: Progress, x_result_token: str = Header("")):
    progress = checked(analysis_id, x_result_token)["progress"]
    if body.event:
        progress["events"] = (progress["events"] + [{"seconds": body.seconds, "text": body.event}])[-200:]
    if body.todos is not None:
        progress["todos"] = body.todos
    store.update(analysis_id, progress=progress)
    return {"saved": True, "served_by": POD}


@app.post("/api/analyses/{analysis_id}/result")
def save_result(analysis_id: str, result: dict, x_result_token: str = Header("")):
    if checked(analysis_id, x_result_token)["status"] == "done":  # the first answer wins - a late pod changes nothing
        return {"saved": False, "served_by": POD}
    store.update(analysis_id, status="done", result=result)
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

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8112)))
