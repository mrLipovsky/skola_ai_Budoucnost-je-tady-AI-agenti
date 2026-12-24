"""The support desk as a web server - the API for the chat UI in ../frontend.

The graph runs INSIDE this process: one call per customer message. The chat
itself lives in the checkpoint store, not in the pod. So message 1 can go to
pod A and message 2 to pod B - pod B still knows the whole chat.

Who the customer is comes from the login. In this demo the UI sends it as the
X-Customer-Id header; in a real app it comes from the session cookie or a JWT.
Never from the model, never from the chat text.

    uv run server.py    # http://localhost:8103 - the UI's dev server sends /api here

    POST /api/chat        {"text"}  -> route, tool calls, reply - one JSON per line
    GET  /api/chat                  -> the customer's chat so far, and if a person must answer
    POST /api/chat/new              -> forget the chat, start a new one
    GET  /api/customers             -> the 3 demo customers
    GET  /api/crm                   -> what the agents did: credits, resets, tickets

The staff inbox - the people behind the "human" hand-over:

    GET  /api/staff/inbox                     -> the chats in a hand-over, and which of them wait
    GET  /api/staff/chats/{customer_id}       -> one chat, for the person who answers it
    POST /api/staff/chats/{customer_id}/reply {"text", "close"} -> resumes the waiting run

A waiting chat is not a waiting pod: interrupt() saved the run in the
checkpoint store, and the reply can come to any pod, minutes or days later.
In a real app only a logged-in employee can call /api/staff - not built here.
"""

import json
import logging
import os
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

import crm
from checkpointer import open_checkpointer
from graph import build_graph
from tools import DATA

POD = socket.gethostname()  # in Kubernetes: the pod name - the UI shows which replica answered
graph = None

# the agent's steps go to stdout too: kubectl -n telecom logs -l app=backend -f --prefix
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("telecom")
for name in ("httpx", "httpx2"):  # not every HTTP call to the model
    logging.getLogger(name).setLevel(logging.WARNING)


def emit(thread: str, event: dict) -> str:
    """One step: a line in the pod's log, and a JSON line for the browser."""
    log.info("%s %s", thread, json.dumps(event, ensure_ascii=False, default=str)[:300])
    return json.dumps(event) + "\n"


@asynccontextmanager
async def lifespan(app: FastAPI):
    global graph
    crm.init()
    async with open_checkpointer() as checkpointer:
        graph = build_graph(checkpointer)
        yield


app = FastAPI(title="Snezka Mobile - support", lifespan=lifespan)


class Message(BaseModel):
    text: str


class StaffReply(BaseModel):
    text: str
    close: bool = False  # True: the hand-over ends, the next message goes to the router again


def thread(customer_id: str) -> dict:
    # one customer = one chat = one thread. customer_id goes along for the tools
    return {"configurable": {"thread_id": f"chat-{customer_id}", "customer_id": customer_id}}


def login(customer_id: str) -> dict:
    if customer_id not in DATA["customers"]:
        raise HTTPException(401, "Not logged in.")
    return thread(customer_id)


def transcript(state) -> list[dict]:
    """The chat as the customer sees it: no tool calls, no notes."""
    rows = []
    for m in state.values.get("messages", []):
        if isinstance(m, HumanMessage):
            rows.append({"role": "customer", "text": m.text})
        elif isinstance(m, AIMessage) and m.text and not m.tool_calls:
            rows.append({"role": m.name or "agent", "text": m.text})
    return rows


@app.post("/api/chat")
async def chat(body: Message, x_customer_id: str = Header("")):
    config = login(x_customer_id)
    log.info("%s customer: %s", x_customer_id, body.text)
    with_person = (await graph.aget_state(config)).values.get("with_person")

    async def events():
        try:
            if with_person:  # the graph skips the router: the message goes straight to the person
                yield emit(x_customer_id, {"type": "route", "department": "staff", "direct": True,
                                           "reason": "the chat is with a person"})
            # subgraphs=True: we also see the steps INSIDE the department agent - each tool call, live
            async for namespace, update in graph.astream({"messages": [("user", body.text)]}, config,
                                                         stream_mode="updates", subgraphs=True):
                for node, output in update.items():
                    if node == "__interrupt__":  # staff waits for a person - saved, the call ends here
                        yield emit(x_customer_id, {"type": "waiting", "ticket": output[0].value["ticket"]})
                        continue
                    messages = (output or {}).get("messages", [])
                    if not namespace:  # a step of the outer graph is done - the UI lights it up
                        yield emit(x_customer_id, {"type": "node", "node": node})
                    if node == "router":
                        yield emit(x_customer_id, {"type": "route", "department": output["department"],
                                                   "reason": output["reason"]})
                    elif node == "check" and output.get("retry"):  # the last reply was taken back
                        yield emit(x_customer_id, {"type": "check", "text": "the reply promised a credit that the CRM "
                                                                            "does not have - taken back"})
                    elif namespace:  # inside billing / tech / sales
                        department = namespace[0].split(":")[0]
                        for m in messages:
                            if isinstance(m, AIMessage) and m.tool_calls:
                                for call in m.tool_calls:
                                    yield emit(x_customer_id, {"type": "tool", "department": department,
                                                               "name": call["name"], "args": call["args"]})
                            elif isinstance(m, ToolMessage):
                                yield emit(x_customer_id, {"type": "tool_result", "department": department,
                                                           "name": m.name, "text": m.text})
                    else:  # a team (or check) is done: its last message is the answer
                        reply = next((m for m in reversed(messages) if isinstance(m, AIMessage) and m.text), None)
                        if reply:
                            yield emit(x_customer_id, {"type": "reply", "department": reply.name or node,
                                                       "text": reply.text, "served_by": POD})
        except Exception as error:  # the model is down ... the customer's message stays saved
            log.exception("%s run failed", x_customer_id)
            yield emit(x_customer_id, {"type": "error", "text": f"{type(error).__name__}: {error}"})

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Served-By": POD, "X-Accel-Buffering": "no"})


@app.get("/api/chat")
async def history(x_customer_id: str = Header("")):
    state = await graph.aget_state(login(x_customer_id))
    # waiting: the UI asks again every few seconds - the person's answer comes from another browser
    return {"messages": transcript(state), "waiting": bool(state.interrupts), "served_by": POD}


@app.post("/api/chat/new")
async def new_chat(x_customer_id: str = Header("")):
    await graph.checkpointer.adelete_thread(login(x_customer_id)["configurable"]["thread_id"])
    return {"new": True}


@app.get("/api/customers")
async def customers():
    return {"customers": [{"id": cid, "name": c["name"], "plan": c["plan"], "postcode": c["postcode"]}
                          for cid, c in DATA["customers"].items()], "demo": DATA["demo"]}


@app.get("/api/crm")
async def actions():
    return {"actions": crm.actions(), "served_by": POD}


@app.get("/api/staff/inbox")
async def inbox():
    """Every chat in a hand-over. Here: a look at each customer's thread - 3 customers.
    With many customers: a table of open hand-overs, written by the human node."""
    asks = []
    for customer_id, customer in DATA["customers"].items():
        state = await graph.aget_state(thread(customer_id))
        if not state.values.get("with_person"):
            continue
        rows = transcript(state)
        asks.append({"customer_id": customer_id, "name": customer["name"], "plan": customer["plan"],
                     "ticket": state.values["ticket"], "reason": state.values["reason"],
                     "waiting": bool(state.interrupts),  # False: the person answered, the customer is next
                     "last": next((r["text"] for r in reversed(rows) if r["role"] == "customer"), ""),
                     "updated": state.created_at})
    return {"asks": sorted(asks, key=lambda a: a["updated"] or "", reverse=True), "served_by": POD}


def staff_thread(customer_id: str) -> dict:
    if customer_id not in DATA["customers"]:
        raise HTTPException(404, f"There is no customer {customer_id}.")
    return thread(customer_id)


@app.get("/api/staff/chats/{customer_id}")
async def staff_chat(customer_id: str):
    state = await graph.aget_state(staff_thread(customer_id))
    customer = DATA["customers"][customer_id]
    return {"customer_id": customer_id, "name": customer["name"], "plan": customer["plan"],
            "postcode": customer["postcode"], "ticket": state.values.get("ticket"),
            "reason": state.values.get("reason"), "with_person": bool(state.values.get("with_person")),
            "waiting": bool(state.interrupts), "messages": transcript(state), "served_by": POD}


@app.post("/api/staff/chats/{customer_id}/reply")
async def staff_reply(customer_id: str, body: StaffReply):
    config = staff_thread(customer_id)
    if not body.text.strip():
        raise HTTPException(400, "Write an answer.")
    if not (await graph.aget_state(config)).interrupts:
        raise HTTPException(409, "This chat does not wait for a person.")
    log.info("%s staff: %s%s", customer_id, body.text, " (closed)" if body.close else "")
    # the run goes on from the staff node: interrupt() returns this dict
    await graph.ainvoke(Command(resume=body.model_dump()), config)
    return await staff_chat(customer_id)


@app.post("/api/admin/reset")
async def reset():
    for customer_id in DATA["customers"]:
        await graph.checkpointer.adelete_thread(f"chat-{customer_id}")
    crm.reset()
    return {"reset": True}


@app.get("/api/health")
async def health():
    await graph.checkpointer.aget_tuple({"configurable": {"thread_id": "health"}})  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8103)))
