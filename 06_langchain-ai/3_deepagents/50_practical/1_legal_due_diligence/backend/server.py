"""The deal team's web server - the API for the UI in ../frontend.

It has no agent and no model inside. "Review the data room" starts a
Kubernetes Job (jobs.py): the Job fetches the contracts, a lead agent hands
each contract to its own reviewer sub-agent, and the Job sends every finished
review (/progress) and then the memo (/result) back. The UI asks for the
status every few seconds. A web request never waits for the model.

    uv run server.py    # http://localhost:8111 - on the laptop the "Job" is a local process

    GET  /api/datarooms                         -> the deals and their contracts
    GET  /api/datarooms/{id}/files/{name}       -> one contract, to read a flag in its place
    POST /api/reviews         {"dataroom_id"}   -> a new review, its Job starts
    GET  /api/reviews                           -> the latest reviews with their progress
    GET  /api/reviews/{id}/input                -> the Job fetches the deal + contracts here (token)
    POST /api/reviews/{id}/progress             -> the Job reports each step here (token)
    POST /api/reviews/{id}/result               -> the Job sends its memo here (token)
"""

import os
import secrets
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

import datarooms
import jobs
import store

POD = socket.gethostname()
# where a Job reaches this server: the Service in the cluster, localhost on the laptop
CALLBACK_URL = os.environ.get("CALLBACK_URL", "http://localhost:8111")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    yield


app = FastAPI(title="Morava Capital - due diligence", lifespan=lifespan)


class NewReview(BaseModel):
    dataroom_id: str


class Progress(BaseModel):
    seconds: float
    event: str | None = None
    started: str | None = None   # a reviewer got this contract
    file: str | None = None      # the review of this contract is back
    todos: list[dict] | None = None


def checked(review_id: str, token: str) -> dict:
    review = store.get(review_id)
    if review is None:
        raise HTTPException(404, f"No review {review_id}")
    if not secrets.compare_digest(token, review["token"]):  # only the Job we started may read or answer
        raise HTTPException(403, "Wrong token")
    return review


def for_the_ui(review: dict) -> dict:
    """The Job knows if it runs or failed; only the result says it is done."""
    review.pop("token", None)  # never send the token to the browser
    if review["status"] in ("queued", "running") and review["job"]:
        job = jobs.status(review["job"])
        review["failed_pods"] = job["failed_pods"]
        if job["status"] in ("queued", "running"):
            review["status"] = job["status"]
        elif job["status"] == "failed":
            review["status"] = "failed"
            store.update(review["id"], status="failed")
        elif job["status"] in ("succeeded", "deleted"):  # ended without a result: the POST failed
            review["status"] = "failed"
    return review


@app.get("/api/datarooms")
def list_datarooms():
    return {"datarooms": [{"id": rid, **room, "files": list(datarooms.files(rid))}
                          for rid, room in datarooms.ROOMS.items()]}


@app.get("/api/datarooms/{dataroom_id}/files/{name}", response_class=PlainTextResponse)
def read_file(dataroom_id: str, name: str):
    text = datarooms.files(dataroom_id).get(name) if dataroom_id in datarooms.ROOMS else None
    if text is None:
        raise HTTPException(404, f"No file {name} in {dataroom_id}")
    return text


@app.post("/api/reviews")
def new_review(body: NewReview):
    if body.dataroom_id not in datarooms.ROOMS:
        raise HTTPException(404, f"No data room {body.dataroom_id}")
    review_id = secrets.token_hex(4)
    token = secrets.token_urlsafe(16)
    store.add(review_id, body.dataroom_id, token)
    base = f"{CALLBACK_URL}/api/reviews/{review_id}"
    job = jobs.start(review_id, {
        "DATAROOM_ID": body.dataroom_id,
        "INPUT_URL": f"{base}/input",
        "PROGRESS_URL": f"{base}/progress",
        "RESULT_URL": f"{base}/result",
        "RESULT_TOKEN": token,
    })
    store.update(review_id, job=job)
    return for_the_ui(store.get(review_id))


@app.get("/api/reviews")
def list_reviews():
    return {"reviews": [for_the_ui(r) for r in store.latest()], "served_by": POD}


@app.get("/api/reviews/{review_id}/input")
def review_input(review_id: str, x_result_token: str = Header("")):
    review = checked(review_id, x_result_token)
    # a new pod after a crash starts again from zero: forget the old progress
    store.update(review_id, status="running", progress={"events": [], "started": [], "reviewed": [], "todos": []})
    room_id = review["dataroom_id"]
    return {"dataroom": datarooms.ROOMS[room_id], "files": datarooms.files(room_id)}


@app.post("/api/reviews/{review_id}/progress")
def save_progress(review_id: str, body: Progress, x_result_token: str = Header("")):
    progress = checked(review_id, x_result_token)["progress"]
    if body.event:
        progress["events"].append({"seconds": body.seconds, "text": body.event})
    if body.started and body.started not in progress["started"]:
        progress["started"].append(body.started)
    if body.file and body.file not in progress["reviewed"]:
        progress["reviewed"].append(body.file)
    if body.todos is not None:
        progress["todos"] = body.todos
    store.update(review_id, progress=progress)
    return {"saved": True, "served_by": POD}


@app.post("/api/reviews/{review_id}/result")
def save_result(review_id: str, result: dict, x_result_token: str = Header("")):
    if checked(review_id, x_result_token)["status"] == "done":  # the first memo wins - a late pod changes nothing
        return {"saved": False, "served_by": POD}
    store.update(review_id, status="done", result=result)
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

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8111)))
