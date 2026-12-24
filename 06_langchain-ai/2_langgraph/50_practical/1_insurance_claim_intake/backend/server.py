"""The claim intake as a web server - the API for the UI in ../frontend.

The graph runs INSIDE this process: one call per new claim, and one per
adjuster decision. When a claim needs a person, LangGraph saves the run in the
checkpoint store and the HTTP call ends. Nothing waits. The adjuster's answer -
a minute or a week later, on any replica - loads the run and goes on.

    uv run server.py    # http://localhost:8101 - the UI's dev server sends /api here

    POST /api/claims                {"policy_id", "text"}  -> the graph's steps, one JSON per line
    GET  /api/claims                                       -> every claim, with what the graph found
    POST /api/claims/{id}/decision  {"action", "payout_eur", "note"} -> resumes a waiting claim
    GET  /api/examples                                     -> the 4 demo claims
    POST /api/admin/reset                                  -> delete every claim
"""

import json
import logging
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel

import claims
import rules
from checkpointer import open_checkpointer
from graph import build_graph

POD = socket.gethostname()  # in Kubernetes: the pod name - the UI shows which replica answered
EXAMPLES = json.loads((Path(__file__).parent / "data" / "policies.json").read_text())["examples"]
graph = None

# the agent's steps go to stdout too: kubectl -n claims logs -l app=backend -f --prefix
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("claims")
for name in ("httpx", "httpx2"):  # not every HTTP call to the model
    logging.getLogger(name).setLevel(logging.WARNING)


def emit(thread: str, event: dict) -> str:
    """One step: a line in the pod's log, and a JSON line for the browser."""
    log.info("%s %s", thread, json.dumps(event, ensure_ascii=False, default=str)[:300])
    return json.dumps(event) + "\n"


@asynccontextmanager
async def lifespan(app: FastAPI):
    global graph
    claims.init()
    async with open_checkpointer() as checkpointer:
        graph = build_graph(checkpointer)
        yield


app = FastAPI(title="Elbe Mutual - claim intake", lifespan=lifespan)


class NewClaim(BaseModel):
    policy_id: str
    text: str


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    payout_eur: float = 0
    note: str = ""


def config(claim_id: str) -> dict:
    return {"configurable": {"thread_id": claim_id}}  # one claim = one thread


def run(claim_id: str, payload) -> StreamingResponse:
    """Run the graph until it ends or waits for a person, and send each step as it happens."""

    async def events():
        yield emit(claim_id, {"type": "claim", "claim_id": claim_id})
        try:
            async for update in graph.astream(payload, config(claim_id), stream_mode="updates"):
                for node, output in update.items():
                    if node == "__interrupt__":  # saved in the checkpoint store - the call ends here
                        yield emit(claim_id, {"type": "waiting", "request": output[0].value})
                    else:
                        yield emit(claim_id, {"type": "step", "node": node, "data": output or {}})
        except Exception as error:  # the model is down ... the last finished step stays saved
            log.exception("%s run failed", claim_id)
            yield emit(claim_id, {"type": "error", "text": f"{type(error).__name__}: {error}"})

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Served-By": POD, "X-Accel-Buffering": "no"})


@app.post("/api/claims")
async def new_claim(body: NewClaim):
    if body.policy_id.upper() not in rules.POLICIES:
        raise HTTPException(404, f"There is no policy {body.policy_id}.")
    claim_id = claims.create(body.policy_id, body.text)
    log.info("%s new claim on %s: %s", claim_id, body.policy_id.upper(), body.text)
    return run(claim_id, {"claim_id": claim_id, "policy_id": body.policy_id.upper(), "text": body.text})


@app.post("/api/claims/{claim_id}/decision")
async def decide(claim_id: str, body: Decision):
    state = await graph.aget_state(config(claim_id))
    if not state.interrupts:
        raise HTTPException(409, "This claim does not wait for an adjuster.")
    if body.action == "approve" and (error := rules.check_payout(state.values["policy_id"], body.payout_eur)):
        raise HTTPException(400, error)
    log.info("%s adjuster: %s", claim_id, json.dumps(body.model_dump(), ensure_ascii=False))
    return run(claim_id, Command(resume=body.model_dump()))


@app.get("/api/claims")
async def list_claims():
    rows = []
    for row in claims.all_claims():
        state = await graph.aget_state(config(row["id"]))
        values = state.values
        rows.append(row | {
            "waiting": state.interrupts[0].value if state.interrupts else None,
            "next": list(state.next),  # not empty and not waiting = the run stopped (a crash, a restart)
            **{key: values.get(key) for key in ("facts", "policy", "history", "damage", "route", "signals",
                                                 "recommendation", "decision", "letter")},
        })
    return {"claims": rows, "served_by": POD}


@app.get("/api/examples")
async def examples():
    return {"examples": EXAMPLES, "policies": rules.POLICIES}


@app.post("/api/admin/reset")
async def reset():
    for row in claims.all_claims():
        await graph.checkpointer.adelete_thread(row["id"])
    claims.reset()
    return {"reset": True}


@app.get("/api/health")
async def health():
    await graph.checkpointer.aget_tuple(config("health"))  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8101)))
