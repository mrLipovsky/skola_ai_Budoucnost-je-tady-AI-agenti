"""The fraud queue - the API for the analysts' UI in ../frontend.

The night run (night_run.py, a CronJob) leaves each alert as a saved run in
the checkpoint store: done, or paused before block_card. This server reads
those runs and lets an analyst decide. A decision loads the paused run and
continues it - the agent blocks the card (or not) and writes its report.
No process waited in between: the pause was a row in the database.

    uv run server.py    # http://localhost:8003 - the UI's dev server sends /api here

    GET  /api/cases                           -> every alert, its status, the evidence, the report
    POST /api/cases/{alert_id}/decision       -> {"type": "approve" | "edit" | "reject", "text": "..."}
    POST /api/runs  · GET /api/runs           -> "Run triage now": a Job from the CronJob
    POST /api/admin/reset                     -> delete every run (the demo starts again)
"""

import json
import logging
import os
import socket
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

import jobs
from agent import build_agent
from checkpointer import open_checkpointer
from tools import BANK

POD = socket.gethostname()

# the analyst's decisions and the agent's steps after them go to stdout too:
# kubectl -n fraud logs -l app=backend -f --prefix  (the night run logs in its Job)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("fraud")
for name in ("httpx", "httpx2"):  # not every HTTP call to the model
    logging.getLogger(name).setLevel(logging.WARNING)
agent = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent
    async with open_checkpointer() as checkpointer:
        agent = build_agent(checkpointer)
        yield


app = FastAPI(title="Vltava Bank - fraud queue", lifespan=lifespan)


class Decision(BaseModel):
    type: Literal["approve", "edit", "reject"]
    text: str = ""  # edit: the new reason · reject: the note the agent reads


def config(alert_id: str) -> dict:
    return {"configurable": {"thread_id": alert_id}, "recursion_limit": 30}


async def case(alert_id: str) -> dict:
    """One alert as the analyst sees it - read from the saved run."""
    alert = BANK["alerts"][alert_id]
    state = await agent.aget_state(config(alert_id))
    messages = state.values.get("messages", [])
    waiting = [r for i in state.interrupts for r in i.value["action_requests"]]
    report = state.values.get("structured_response")

    if not messages:
        status = "new"  # the night run has not seen it yet
    elif waiting:
        status = "waiting"
    elif report:
        status = report.verdict
    else:
        status = "running"

    steps = []
    for m in messages:
        if isinstance(m, AIMessage):
            steps += [{"tool": c["name"], "args": c["args"]} for c in m.tool_calls]
        elif isinstance(m, ToolMessage):
            steps.append({"tool": m.name, "result": m.text[:400]})

    return {
        "alert_id": alert_id,
        "customer": BANK["customers"][alert["customer_id"]]["name"],
        "card_id": alert["card_id"],
        "rule": alert["rule"],
        "rule_score": alert["rule_score"],
        "status": status,
        "proposed": waiting[0] if waiting else None,  # {"name": "block_card", "args": {...}, "description": ...}
        "report": report.model_dump() if report else None,
        "steps": steps,
        "updated_at": state.created_at,
    }


@app.get("/api/cases")
async def cases():
    rows = [await case(alert_id) for alert_id in BANK["alerts"]]
    order = {"waiting": 0, "running": 1, "unclear": 2, "fraud": 3, "genuine": 4, "new": 5}
    return {"cases": sorted(rows, key=lambda c: order.get(c["status"], 9)), "served_by": POD}


@app.post("/api/cases/{alert_id}/decision")
async def decide(alert_id: str, body: Decision):
    if alert_id not in BANK["alerts"]:
        raise HTTPException(404, f"No alert {alert_id}")
    current = await case(alert_id)
    if current["status"] != "waiting":
        raise HTTPException(409, f"{alert_id} does not wait for a decision (status: {current['status']})")

    proposed = current["proposed"]
    if body.type == "approve":
        decision = {"type": "approve"}
    elif body.type == "edit":
        args = {**proposed["args"], "reason": body.text or proposed["args"].get("reason", "")}
        decision = {"type": "edit", "edited_action": {"name": proposed["name"], "args": args}}
    else:
        decision = {"type": "reject", "message": body.text or "The analyst rejected the block."}

    # load the paused run from the database and let it finish: block (or not), then the report
    log.info("%s analyst: %s", alert_id, json.dumps(decision, ensure_ascii=False))
    async for update in agent.astream(Command(resume={"decisions": [decision]}), config(alert_id),
                                      stream_mode="updates"):
        for output in update.values():
            for message in (output or {}).get("messages", []):
                if isinstance(message, AIMessage):
                    for call in message.tool_calls:
                        log.info("%s -> %s(%s)", alert_id, call["name"], call["args"])
                elif isinstance(message, ToolMessage):
                    log.info("%s <- %s: %s", alert_id, message.name, message.text[:100])
    log.info("%s %s", alert_id, (await case(alert_id))["status"])
    return await case(alert_id)


@app.post("/api/runs")
def start_run():
    return {"started": jobs.start()}


@app.get("/api/runs")
def list_runs():
    return {"runs": jobs.runs(), "runner": jobs.RUNNER}


@app.post("/api/admin/reset")
async def reset():
    for alert_id in BANK["alerts"]:
        await agent.checkpointer.adelete_thread(alert_id)
    return {"reset": True}


@app.get("/api/health")
async def health():
    await agent.checkpointer.aget_tuple(config("health"))  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8003)))
