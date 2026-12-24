"""The personal assistant as a web server - the API for the chat UI in ../frontend.

One message = one request:
  1. one agent turn on the chat's thread (short-term memory), the reply goes
     to the browser at once
  2. the memory manager on the same message (long-term memory), then what it
     changed goes to the browser too

Chats and facts live in the database, nothing stays in this pod - so two
replicas can serve the same user.

    uv run server.py    # http://localhost:8005

    GET    /api/users                                    the users (the UI's "login")
    POST   /api/users                 {"name": "..."}    a new user
    DELETE /api/users/{user}                             the user, the chats AND the facts
    GET    /api/users/{user}/chats                       the chats, newest first
    POST   /api/users/{user}/chats                       a new, empty chat
    GET    /api/users/{user}/chats/{chat}                the messages - from the checkpointer
    POST   /api/users/{user}/chats/{chat} {"text": "..."} -> the reply + memory changes, one JSON per line
    DELETE /api/users/{user}/chats/{chat}                the messages go, the facts stay
    GET    /api/users/{user}/memories                    the facts - from the store
    DELETE /api/users/{user}/memories/{fact}
"""

import json
import logging
import os
import re
import secrets
import socket
import unicodedata
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel

from agent import Context, build_agent
from database import open_memory
from memory import USERS, chats, memories, saved_facts, update_memory

POD = socket.gethostname()  # in Kubernetes: the pod name - the UI shows which replica answered
SEED_USERS = {"jana": "Jana", "petr": "Petr"}  # an empty database starts with these two
checkpointer = store = agent = None

# every turn goes to stdout too: kubectl -n memory logs -l app=backend -f --prefix
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("assistant")
logging.getLogger("httpx").setLevel(logging.WARNING)  # not every HTTP call to the model


@asynccontextmanager
async def lifespan(app: FastAPI):
    global checkpointer, store, agent
    async with open_memory() as (checkpointer, store):
        agent = build_agent(checkpointer, store)
        if not await store.asearch(USERS, limit=1):
            for user_id, name in SEED_USERS.items():
                await store.aput(USERS, user_id, {"name": name})
        yield


app = FastAPI(title="Pal - a personal assistant that remembers", lifespan=lifespan)


class Message(BaseModel):
    text: str


class NewUser(BaseModel):
    name: str


def thread(user_id: str, chat_id: str) -> dict:
    # one chat = one thread. A thread_id is global, so it names the user too:
    # Jana's chat "a1b2" and Petr's chat "a1b2" are never the same thread.
    return {"configurable": {"thread_id": f"{user_id}/{chat_id}"}, "recursion_limit": 25}


async def find_user(user_id: str):
    user = await store.aget(USERS, user_id)
    if not user:
        raise HTTPException(404, f"no user '{user_id}'")
    return user


async def find_chat(user_id: str, chat_id: str):
    # the chat must be in THIS user's list - a chat id alone opens nothing
    chat = await store.aget(chats(user_id), chat_id)
    if not chat:
        raise HTTPException(404, f"no chat '{chat_id}' for '{user_id}'")
    return chat


async def saved_messages(user_id: str, chat_id: str) -> list:
    saved = await checkpointer.aget_tuple(thread(user_id, chat_id))
    return saved.checkpoint["channel_values"].get("messages", []) if saved else []


def to_events(message) -> list[dict]:
    if isinstance(message, HumanMessage):
        return [{"type": "user", "text": message.text}]
    if isinstance(message, AIMessage) and message.text:
        return [{"type": "reply", "text": message.text}]
    return []


def line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def iso(moment: datetime) -> str:
    # the SQLite store returns UTC without a time zone, Postgres with one
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).isoformat()


# --- users ------------------------------------------------------------------------


@app.get("/api/users")
async def list_users():
    items = await store.asearch(USERS, limit=1000)
    return [{"id": item.key, "name": item.value["name"]} for item in sorted(items, key=lambda i: i.created_at)]


@app.post("/api/users")
async def create_user(body: NewUser):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "the name is empty")
    # "Lukáš" -> "lukas", and "lukas-2" when "lukas" is taken
    base = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())
    base = base.strip("-") or "user"
    user_id, n = base, 2
    while await store.aget(USERS, user_id):
        user_id, n = f"{base}-{n}", n + 1
    await store.aput(USERS, user_id, {"name": name})
    return {"id": user_id, "name": name}


@app.delete("/api/users/{user_id}")
async def delete_user(user_id: str):
    # "forget me" must clear BOTH memories: every thread, and every fact
    await find_user(user_id)
    for chat in await store.asearch(chats(user_id), limit=1000):
        await checkpointer.adelete_thread(thread(user_id, chat.key)["configurable"]["thread_id"])
        await store.adelete(chats(user_id), chat.key)
    for fact in await saved_facts(store, user_id):
        await store.adelete(memories(user_id), fact.key)
    await store.adelete(USERS, user_id)
    return {"deleted": user_id}


# --- chats: short-term memory --------------------------------------------------------


@app.get("/api/users/{user_id}/chats")
async def list_chats(user_id: str):
    items = await store.asearch(chats(user_id), limit=1000)
    items.sort(key=lambda item: item.updated_at, reverse=True)
    return [{"id": i.key, "title": i.value["title"], "updated_at": iso(i.updated_at)} for i in items]


@app.post("/api/users/{user_id}/chats")
async def create_chat(user_id: str):
    await find_user(user_id)
    chat_id = secrets.token_hex(4)
    await store.aput(chats(user_id), chat_id, {"title": "New chat"})
    return {"id": chat_id, "title": "New chat", "thread_id": f"{user_id}/{chat_id}"}


@app.get("/api/users/{user_id}/chats/{chat_id}")
async def read_chat(user_id: str, chat_id: str):
    chat = await find_chat(user_id, chat_id)
    events = [e for m in await saved_messages(user_id, chat_id) for e in to_events(m)]
    return {"id": chat_id, "title": chat.value["title"], "thread_id": f"{user_id}/{chat_id}",
            "events": events, "served_by": POD}


@app.post("/api/users/{user_id}/chats/{chat_id}")
async def send(user_id: str, chat_id: str, body: Message):
    user = await find_user(user_id)
    chat = await find_chat(user_id, chat_id)

    async def events():
        log.info("%s/%s user: %s", user_id, chat_id, body.text)
        messages = await saved_messages(user_id, chat_id)
        seen = {m.id for m in messages}
        last_reply = next((m.text for m in reversed(messages) if isinstance(m, AIMessage) and m.text), "")
        # the first message names the chat; every put moves it to the top of the list
        title = chat.value["title"] if messages else body.text[:60]
        await store.aput(chats(user_id), chat_id, {"title": title})
        try:
            # 1. SHORT-TERM: send only the new message - the checkpointer adds the chat so far
            async for update in agent.astream(
                {"messages": [{"role": "user", "content": body.text}]},
                config=thread(user_id, chat_id),
                context=Context(user_id=user_id, name=user.value["name"]),
                stream_mode="updates",
            ):
                for output in update.values():
                    for message in (output or {}).get("messages", []):
                        if message.id not in seen and not isinstance(message, HumanMessage):
                            seen.add(message.id)
                            for event in to_events(message):
                                log.info("%s/%s pal: %s", user_id, chat_id, event["text"][:200])
                                yield line(event)

            # 2. LONG-TERM: one more model call - does the message hold a fact worth keeping?
            changes = await update_memory(store, user_id, chat_id, body.text, last_reply)
            for change in changes:
                log.info("%s/%s memory: %s", user_id, chat_id, json.dumps(change, ensure_ascii=False))
                yield line(change)
            yield line({"type": "memory_done", "changes": len(changes)})
        except Exception as error:  # the model is down ... the last checkpoint stays
            log.exception("%s/%s turn failed", user_id, chat_id)
            yield line({"type": "error", "text": f"{type(error).__name__}: {error}"})

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Served-By": POD, "X-Accel-Buffering": "no"})


@app.delete("/api/users/{user_id}/chats/{chat_id}")
async def delete_chat(user_id: str, chat_id: str):
    # the messages go, the facts learned in this chat stay - they belong to the user
    await find_chat(user_id, chat_id)
    await checkpointer.adelete_thread(f"{user_id}/{chat_id}")
    await store.adelete(chats(user_id), chat_id)
    return {"deleted": chat_id}


# --- facts: long-term memory -----------------------------------------------------


@app.get("/api/users/{user_id}/memories")
async def list_memories(user_id: str):
    titles = {c.key: c.value["title"] for c in await store.asearch(chats(user_id), limit=1000)}
    return [
        {
            "id": item.key,
            "fact": item.value["fact"],
            "previous": item.value.get("previous"),
            "chat_id": item.value["chat_id"],
            "chat_title": titles.get(item.value["chat_id"]),  # None: the chat is deleted, the fact stays
            "learned_at": item.value["learned_at"],
            "updated_at": iso(item.updated_at),
        }
        for item in await saved_facts(store, user_id)
    ]


@app.delete("/api/users/{user_id}/memories/{fact_id}")
async def delete_memory(user_id: str, fact_id: str):
    if not await store.aget(memories(user_id), fact_id):
        raise HTTPException(404, f"no fact '{fact_id}' for '{user_id}'")
    await store.adelete(memories(user_id), fact_id)
    return {"deleted": fact_id}


@app.get("/api/health")
async def health():
    await store.aget(USERS, "health")  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8005)))
