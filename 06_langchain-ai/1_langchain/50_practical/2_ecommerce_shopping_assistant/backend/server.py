"""The shopping assistant as a web server - the API for the shop UI in ../frontend.

The shop's MCP server is its own service (../store_mcp_server, reached by URL).
Each message opens an MCP session with the shopper's id in a header, builds
the agent with the shop's tools, and runs one turn. The chat lives in the
checkpoint store, the cart in the shop's server - nothing stays in this pod,
so two replicas can serve the same shopper.

    cd ../store_mcp_server && uv run server.py --http   # the shop, first
    uv run server.py                                    # http://localhost:8002

    POST /api/chat/{shopper_id}  {"text": "..."}  -> the agent's steps, one JSON per line
    GET  /api/chat/{shopper_id}                   -> the chat so far
    GET  /api/cart/{shopper_id}                   -> the cart, from the shop's server
    GET  /api/admin/threads · POST /api/admin/reset
"""

import json
import logging
import os
import socket
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from agent import build_agent
from checkpointer import open_checkpointer

STORE_URL = os.environ.get("STORE_MCP_URL", "http://localhost:8020/mcp")
POD = socket.gethostname()  # in Kubernetes: the pod name - the UI shows which replica answered
checkpointer = None

# the agent's steps go to stdout too: kubectl -n shop logs -l app=backend -f --prefix
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("shop")
for name in ("httpx", "httpx2"):  # not every HTTP call to the model and the shop
    logging.getLogger(name).setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global checkpointer
    async with open_checkpointer() as saver:
        checkpointer = saver
        yield


app = FastAPI(title="Peak & Trail - shopping assistant", lifespan=lifespan)


class Message(BaseModel):
    text: str


def config(shopper_id: str) -> dict:
    # one shopper = one thread. The same id names the cart in the shop's server.
    return {"configurable": {"thread_id": shopper_id}, "recursion_limit": 25}


def store(shopper_id: str) -> MCPAdapter:
    # the shopper id goes in a header: CODE decides whose cart it is, never the model
    return MCPAdapter({"mcpServers": {"store": {"url": STORE_URL, "headers": {"X-Shopper-Id": shopper_id}}}})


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


async def saved_messages(shopper_id: str) -> list:
    saved = await checkpointer.aget_tuple(config(shopper_id))
    return saved.checkpoint["channel_values"].get("messages", []) if saved else []


@app.post("/api/chat/{shopper_id}")
async def chat(shopper_id: str, body: Message):
    async def events():
        seen = {m.id for m in await saved_messages(shopper_id)}  # the UI has these already
        log.info("%s user: %s", shopper_id, body.text)
        try:
            # one MCP session for this turn: add_to_cart and view_cart see the same cart
            async with store(shopper_id) as mcp:
                agent = build_agent(await mcp.list_tools(), checkpointer)
                async for update in agent.astream(
                    {"messages": [{"role": "user", "content": body.text}]},
                    config=config(shopper_id),
                    stream_mode="updates",
                ):
                    for output in update.values():
                        for message in (output or {}).get("messages", []):
                            if message.id not in seen and not isinstance(message, HumanMessage):
                                seen.add(message.id)
                                for event in to_events(message):
                                    log.info("%s %s", shopper_id, json.dumps(event, ensure_ascii=False)[:300])
                                    yield json.dumps(event) + "\n"
        except Exception as error:  # the model or the shop is down ... the last checkpoint stays
            log.exception("%s turn failed", shopper_id)
            yield json.dumps({"type": "error", "text": f"{type(error).__name__}: {error}"}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Served-By": POD, "X-Accel-Buffering": "no"})


@app.get("/api/chat/{shopper_id}")
async def history(shopper_id: str):
    events = [e for m in await saved_messages(shopper_id) for e in to_events(m)]
    return {"thread_id": shopper_id, "events": events, "served_by": POD}


@app.get("/api/cart/{shopper_id}")
async def cart(shopper_id: str):
    async with store(shopper_id) as mcp:
        result = await mcp.client.call_tool("view_cart", {})
    return result.structured_content


@app.get("/api/admin/threads")
async def threads():
    rows, ids = [], []
    async for checkpoint in checkpointer.alist(None):  # every checkpoint of every thread
        thread_id = checkpoint.config["configurable"]["thread_id"]
        if thread_id not in ids:
            ids.append(thread_id)
            messages = checkpoint.checkpoint["channel_values"].get("messages", [])
            rows.append({"thread_id": thread_id, "messages": len(messages), "updated_at": checkpoint.checkpoint["ts"]})
    return {"threads": rows, "served_by": POD}


@app.post("/api/admin/reset")
async def reset():
    # read all ids first: alist() holds the saver's one connection until the loop ends,
    # so a delete inside the loop waits for it forever (Postgres)
    ids = {checkpoint.config["configurable"]["thread_id"] async for checkpoint in checkpointer.alist(None)}
    for thread_id in ids:
        await checkpointer.adelete_thread(thread_id)
    async with httpx.AsyncClient() as client:  # the shop empties every cart
        await client.post(STORE_URL.removesuffix("/mcp") + "/admin/reset")
    return {"reset": True}


@app.get("/api/health")
async def health():
    await checkpointer.aget_tuple(config("health"))  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8002)))
