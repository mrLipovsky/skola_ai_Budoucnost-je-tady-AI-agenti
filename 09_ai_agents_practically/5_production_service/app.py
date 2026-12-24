"""The support agent as an HTTP service.

    uv run seed.py
    uv run uvicorn app:app --port 8100

    POST /chat            {"thread_id": "...", "message": "..."}   -> SSE stream
    POST /approve         {"thread_id": "...", "decisions": [...]} -> SSE stream
    GET  /threads         every conversation, and which ones are waiting on a human
    GET  /threads/{id}    the conversation so far
    GET  /usage/{id}      tokens, calls and latency for that thread
    GET  /health
    GET  /                a small browser UI over the above (static/index.html)

THE THREE THINGS THAT ARE HARD ABOUT PUTTING AN AGENT BEHIND HTTP, and where
each is solved:

  1. IT IS SLOW.  A tool-calling turn takes tens of seconds. A request that
     returns nothing until it is finished looks broken and gets retried by
     every proxy in the path. -> stream (see `sse` below).

  2. IT IS STATEFUL, AND THE STATE MUST OUTLIVE THE PROCESS. A conversation
     held in a dict dies on the next deploy. -> AsyncSqliteSaver, keyed by
     thread_id. Restart the server mid-conversation and it continues.

  3. IT STOPS AND WAITS FOR A HUMAN. An interrupt is not an error and it is
     not an answer - it is a request addressed to someone who is not currently
     in the HTTP call. -> /chat ends the stream with an `approval_required`
     event, and /approve resumes the SAME thread later.
"""

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from agent import build_agent, usage_tracker
from tools import close_kb

HERE = Path(__file__).parent
CHECKPOINT_DB = os.getenv("CHECKPOINT_DB", str(HERE / "checkpoints.sqlite"))
UI_PAGE = HERE / "static" / "index.html"

_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the checkpointer for the life of the process.

    `AsyncSqliteSaver.from_conn_string` is an async context manager, so it
    cannot be opened at import time - the connection has to be held open for
    as long as the app serves requests, which is exactly what lifespan is for.
    """
    async with AsyncSqliteSaver.from_conn_string(CHECKPOINT_DB) as checkpointer:
        _state["agent"] = build_agent(checkpointer)
        _state["checkpointer"] = checkpointer
        yield
    close_kb()


app = FastAPI(title="Helix support agent", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str
    thread_id: str = Field(default="default")


class ApproveRequest(BaseModel):
    thread_id: str
    # One decision per pending tool call:
    #   {"type": "approve"}
    #   {"type": "reject", "message": "why"}
    #   {"type": "edit", "edited_action": {"name": "...", "args": {...}}}
    decisions: list[dict]


def sse(event: str, data: dict) -> str:
    """One Server-Sent Event. `\\n\\n` terminates the frame - forget it and the
    client buffers forever waiting for an event that never ends."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def run_agent(payload, thread_id: str) -> AsyncIterator[str]:
    """Drive one turn and translate LangGraph events into SSE.

    `stream_mode=["messages", "updates"]` gives both halves of what a UI needs:
    `messages` is token-by-token output for the typing effect, `updates` is
    which node just finished, which is how the client learns a tool ran or an
    interrupt was raised.
    """
    agent = _state["agent"]
    config = {"configurable": {"thread_id": thread_id}}

    try:
        async for stream_mode, chunk in agent.astream(
            payload, config=config, stream_mode=["messages", "updates"]
        ):
            if stream_mode == "messages":
                message, _meta = chunk
                if getattr(message, "content", None) and message.type == "AIMessageChunk":
                    yield sse("token", {"text": message.content})

            elif stream_mode == "updates":
                for node, update in (chunk or {}).items():
                    if node == "__interrupt__":
                        # The turn stops here. Everything needed to render an
                        # approval screen goes over the wire; the conversation
                        # stays parked in the checkpoint until /approve.
                        interrupt_value = update[0].value
                        yield sse(
                            "approval_required",
                            {
                                "thread_id": thread_id,
                                "action_requests": interrupt_value["action_requests"],
                            },
                        )
                        return
                    for message in (update or {}).get("messages", []) or []:
                        for call in getattr(message, "tool_calls", None) or []:
                            yield sse("tool_call", {"name": call["name"], "args": call["args"]})

        yield sse("done", {"thread_id": thread_id, "usage": usage_tracker.snapshot(thread_id)})

    except Exception as exc:
        # A stream that dies mid-flight leaves the client hanging. Always send
        # a terminal event, even for a failure.
        yield sse("error", {"error": f"{type(exc).__name__}: {exc}"})


@app.post("/chat")
async def chat(request: ChatRequest):
    payload = {"messages": [{"role": "user", "content": request.message}]}
    return StreamingResponse(
        run_agent(payload, request.thread_id),
        media_type="text/event-stream",
        # Without this, nginx buffers the whole response and the streaming you
        # just built is invisible in production while working fine locally.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/approve")
async def approve(request: ApproveRequest):
    """Resume a parked conversation with a human's decision.

    Note this is a DIFFERENT HTTP request, quite possibly hours later, quite
    possibly from a different person on a different machine. Nothing was held
    in memory in between - the thread_id and the checkpoint are the whole
    mechanism.
    """
    payload = Command(resume={"decisions": request.decisions})
    return StreamingResponse(
        run_agent(payload, request.thread_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _text(content) -> str:
    """Message content as one string. Newer models can return a list of content
    blocks; the UI wants text either way."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content or "")


def _pending(snapshot) -> list[dict]:
    """The tool calls a parked thread is waiting on - the same `action_requests`
    the `approval_required` event carried, read back from the checkpoint. This
    is what lets someone who was NOT on the original request see what they
    are being asked to approve."""
    return [
        req
        for intr in snapshot.interrupts
        for req in (intr.value or {}).get("action_requests", [])
    ]


async def _thread_state(thread_id: str) -> dict:
    snapshot = await _state["agent"].aget_state({"configurable": {"thread_id": thread_id}})
    messages = snapshot.values.get("messages", [])
    return {
        "thread_id": thread_id,
        "messages": [
            {
                "type": m.type,
                "content": _text(m.content),
                # Tool calls the assistant made, and the tool a result came from -
                # both are already in the checkpoint; the UI just needs them named
                # so a reloaded conversation shows what happened, not only what
                # was said.
                "tool_calls": [
                    {"name": c["name"], "args": c["args"]}
                    for c in (getattr(m, "tool_calls", None) or [])
                ],
                "name": getattr(m, "name", None),
            }
            for m in messages
        ],
        "waiting_for_approval": bool(snapshot.interrupts),
        "pending": _pending(snapshot),
        # Nodes still to run. Empty means the last turn finished; non-empty
        # means the graph is mid-run (or parked). A client polling a thread
        # that someone ELSE resumed needs this to know when the answer is
        # complete rather than half-written.
        "next": list(snapshot.next),
    }


@app.get("/threads")
async def list_threads():
    """Every conversation the checkpointer knows about, newest first.

    This is what an approval QUEUE reads. It walks the checkpoint store rather
    than an in-memory registry precisely so that a supervisor arriving after a
    restart - or on another machine - sees the same parked threads.

    Walking every checkpoint is fine at lesson scale and not at service scale;
    a real service keeps a small threads table (id, last activity, waiting)
    that the agent updates, and reads that instead.
    """
    newest_ts: dict[str, str] = {}
    async for cp in _state["checkpointer"].alist(None):
        thread_id = cp.config["configurable"]["thread_id"]
        newest_ts.setdefault(thread_id, cp.checkpoint["ts"])

    threads = []
    for thread_id, ts in newest_ts.items():
        state = await _thread_state(thread_id)
        last_human = next(
            (m["content"] for m in reversed(state["messages"]) if m["type"] == "human"), ""
        )
        threads.append(
            {
                "thread_id": thread_id,
                "last_ts": ts,
                "message_count": len(state["messages"]),
                "last_message": last_human[:160],
                "waiting_for_approval": state["waiting_for_approval"],
                "pending": state["pending"],
            }
        )
    threads.sort(key=lambda t: t["last_ts"], reverse=True)
    return {"threads": threads}


@app.get("/threads/{thread_id}")
async def get_thread(thread_id: str):
    return await _thread_state(thread_id)


@app.get("/usage/{thread_id}")
async def get_usage(thread_id: str):
    return {"thread_id": thread_id, **usage_tracker.snapshot(thread_id)}


@app.get("/health")
async def health():
    return {"status": "ok", "checkpoint_db": CHECKPOINT_DB}


@app.get("/", include_in_schema=False)
async def ui():
    """One static page, no build step, no framework - the API above is the
    product, this is a window onto it. Two panels: the customer's chat, and
    the supervisor's approval queue, so both ends of an interrupt are visible
    at once. See static/index.html."""
    return FileResponse(UI_PAGE, media_type="text/html")
