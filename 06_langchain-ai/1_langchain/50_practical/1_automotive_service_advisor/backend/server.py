"""The service desk's web server - the API for the UI in ../frontend.

It has no agent and no model inside. It hands each customer request to a
Kubernetes Job (jobs.py) and waits for the answer: the Job runs the agent
once, sends the RepairOrder back to /result, and exits. The UI asks for the
status every few seconds. A web request never waits for the model.

    uv run server.py    # http://localhost:8001 - on the laptop the "Job" is a local process

    POST /api/requests              {"text": "..."} -> a new request, its Job starts
    GET  /api/requests                              -> the latest requests with their status
    GET  /api/requests/{id}                         -> one request (+ the repair order when done)
    POST /api/requests/{id}/result                  -> the Job sends its RepairOrder here
"""

import os
import secrets
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

import jobs
import store

POD = socket.gethostname()
# where a Job reaches this server: the Service in the cluster, localhost on the laptop
CALLBACK_URL = os.environ.get("CALLBACK_URL", "http://localhost:8001")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    yield


app = FastAPI(title="Moravia Motors - service desk", lifespan=lifespan)


class NewRequest(BaseModel):
    text: str


def with_job_status(request: dict) -> dict:
    """The Job knows if the agent runs or failed; only the result says it is done."""
    request.pop("token", None)  # never send the token to the browser
    if request["status"] in ("queued", "running") and request["job"]:
        job = jobs.status(request["job"])
        request["failed_pods"] = job["failed_pods"]
        if job["status"] in ("queued", "running"):
            request["status"] = job["status"]
        elif job["status"] == "failed":
            request["status"] = "failed"
            store.update(request["id"], status="failed")
        elif job["status"] in ("succeeded", "deleted"):  # ended without a result: the POST failed
            request["status"] = "failed"
    return request


@app.post("/api/requests")
def new_request(body: NewRequest):
    request_id = secrets.token_hex(4)
    token = secrets.token_urlsafe(16)
    store.add(request_id, body.text, token)
    job = jobs.start(request_id, {
        "CUSTOMER_REQUEST": body.text,
        "RESULT_URL": f"{CALLBACK_URL}/api/requests/{request_id}/result",
        "RESULT_TOKEN": token,
    })
    store.update(request_id, job=job)
    return with_job_status(store.get(request_id))


@app.get("/api/requests")
def list_requests():
    return {"requests": [with_job_status(r) for r in store.latest()], "served_by": POD}


@app.get("/api/requests/{request_id}")
def get_request(request_id: str):
    request = store.get(request_id)
    if request is None:
        raise HTTPException(404, f"No request {request_id}")
    return with_job_status(request)


@app.post("/api/requests/{request_id}/result")
def save_result(request_id: str, repair_order: dict, x_result_token: str = Header("")):
    request = store.get(request_id)
    if request is None:
        raise HTTPException(404, f"No request {request_id}")
    if not secrets.compare_digest(x_result_token, request["token"]):  # only our Job may answer
        raise HTTPException(403, "Wrong result token")
    store.update(request_id, status="done", result=repair_order)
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

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8001)))
