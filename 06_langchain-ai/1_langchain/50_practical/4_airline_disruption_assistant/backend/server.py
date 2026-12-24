"""The disruption assistant as a web server - the API for the chat UI in ../frontend.

The agent runs INSIDE this process: one function call per message. When it
asks the passenger to confirm a rebooking, LangGraph saves the run in the
checkpoint store and the HTTP call ends. Nothing waits. The "Confirm" click -
one minute or three days later, on any replica - loads the run and goes on.

    uv run server.py    # http://localhost:8004 - the UI's dev server sends /api here

    POST /api/chat/{booking_ref}          {"text": "..."}   -> the agent's steps, one JSON per line
    POST /api/chat/{booking_ref}/confirm  {"approve": true} -> resumes a paused rebooking
    GET  /api/chat/{booking_ref}                            -> the chat so far + what waits
    GET  /api/admin/threads                                 -> every chat, and which ones wait
    POST /api/admin/reset                                   -> demo data back to the start
"""

import json
import logging
import os
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

import bookings
from agent import REJECT_MESSAGE, build_agent
from checkpointer import open_checkpointer
from tools import find_rebooking_options

POD = socket.gethostname()  # in Kubernetes: the pod name - the UI shows which replica answered
agent = None

# the agent's steps go to stdout too: kubectl -n airline logs -l app=backend -f --prefix
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("airline")
for name in ("httpx", "httpx2"):  # not every HTTP call to the model
    logging.getLogger(name).setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent
    bookings.init()
    async with open_checkpointer() as checkpointer:
        agent = build_agent(checkpointer)
        yield


app = FastAPI(title="Moldau Air - disruption assistant", lifespan=lifespan)


class Message(BaseModel):
    text: str


class Decision(BaseModel):
    approve: bool


def config(thread_id: str) -> dict:
    # one booking = one thread: the chat AND a paused rebooking live here
    return {"configurable": {"thread_id": thread_id.upper()}, "recursion_limit": 25}


# --- the agent's messages as small JSON events for the UI -------------------


def to_events(message) -> list[dict]:
    if isinstance(message, HumanMessage):
        return [{"type": "user", "text": message.text}]
    if isinstance(message, ToolMessage):
        return [{"type": "tool_result", "name": message.name, "text": message.text[:300]}]
    if isinstance(message, AIMessage):
        events = [{"type": "tool_call", "name": c["name"], "args": c["args"]} for c in message.tool_calls]
        if message.text and not message.tool_calls:
            events.append({"type": "reply", "text": message.text})
        return events
    return []


def confirm_card(request: dict) -> dict:
    """The paused rebook_passenger call, with the flight details for the button."""
    args = request["args"]
    options = find_rebooking_options.invoke({"booking_ref": args["booking_ref"]})
    option = next((o for o in options if o.get("option_id") == args["option_id"]), None)
    return {"type": "confirm", "text": request["description"], "booking_ref": args["booking_ref"],
            "option_id": args["option_id"], "option": option}


async def waiting(thread_id: str) -> list[dict]:
    state = await agent.aget_state(config(thread_id))
    return [r for i in state.interrupts for r in i.value["action_requests"]]


def run(thread_id: str, payload) -> StreamingResponse:
    """Run the agent until it ends or pauses, and send each step as it happens."""

    async def events():
        state = await agent.aget_state(config(thread_id))
        seen = {m.id for m in state.values.get("messages", [])}  # the UI has these already
        try:
            async for update in agent.astream(payload, config=config(thread_id), stream_mode="updates"):
                for node, output in update.items():
                    if node == "__interrupt__":  # the run is saved and paused - nothing keeps running
                        for request in output[0].value["action_requests"]:
                            card = confirm_card(request)
                            log.info("%s paused, waits for consent: %s", thread_id, json.dumps(card["option"], ensure_ascii=False))
                            yield json.dumps(card) + "\n"
                        continue
                    for message in (output or {}).get("messages", []):
                        if message.id not in seen and not isinstance(message, HumanMessage):
                            seen.add(message.id)
                            for event in to_events(message):
                                log.info("%s %s", thread_id, json.dumps(event, ensure_ascii=False)[:300])
                                yield json.dumps(event) + "\n"
        except Exception as error:  # the model is down, a tool crashed ... the last checkpoint stays
            log.exception("%s run failed", thread_id)
            yield json.dumps({"type": "error", "text": f"{type(error).__name__}: {error}"}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Served-By": POD, "X-Accel-Buffering": "no"})


# --- the chat ---------------------------------------------------------------


@app.post("/api/chat/{thread_id}")
async def chat(thread_id: str, body: Message):
    if await waiting(thread_id):
        raise HTTPException(409, "Answer the confirmation first.")
    log.info("%s user: %s", thread_id, body.text)
    return run(thread_id, {"messages": [{"role": "user", "content": body.text}]})


@app.post("/api/chat/{thread_id}/confirm")
async def confirm(thread_id: str, body: Decision):
    requests = await waiting(thread_id)
    if not requests:
        raise HTTPException(409, "Nothing waits for a confirmation.")
    log.info("%s passenger %s the rebooking", thread_id, "approved" if body.approve else "rejected")
    decision = {"type": "approve"} if body.approve else {"type": "reject", "message": REJECT_MESSAGE}
    return run(thread_id, Command(resume={"decisions": [decision] * len(requests)}))


@app.get("/api/chat/{thread_id}")
async def history(thread_id: str):
    state = await agent.aget_state(config(thread_id))
    events = [e for m in state.values.get("messages", []) for e in to_events(m)]
    pending = [confirm_card(r) for i in state.interrupts for r in i.value["action_requests"]]
    return {"thread_id": thread_id.upper(), "events": events, "pending": pending[0] if pending else None,
            "served_by": POD}


# --- for the operations team: what runs, what waits --------------------------


async def thread_ids() -> list[str]:
    ids = []
    async for checkpoint in agent.checkpointer.alist(None):  # every checkpoint of every thread
        thread_id = checkpoint.config["configurable"]["thread_id"]
        if thread_id not in ids:
            ids.append(thread_id)
    return ids


@app.get("/api/admin/threads")
async def threads():
    rows = []
    for thread_id in await thread_ids():
        state = await agent.aget_state(config(thread_id))
        messages = state.values.get("messages", [])
        rows.append({
            "thread_id": thread_id,
            "waiting_for": "passenger consent" if state.interrupts else None,
            "messages": len(messages),
            "updated_at": state.created_at,
        })
    return {"threads": rows, "served_by": POD}


@app.post("/api/admin/reset")
async def reset():
    for thread_id in await thread_ids():
        await agent.checkpointer.adelete_thread(thread_id)
    bookings.reset()
    return {"reset": True}


@app.get("/api/health")
async def health():
    await agent.checkpointer.aget_tuple(config("health"))  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8004)))
