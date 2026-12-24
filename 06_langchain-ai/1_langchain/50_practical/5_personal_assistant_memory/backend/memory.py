"""Long-term memory: the facts the assistant keeps about each user.

The store is a key-value database with folders (namespaces). This app uses three:

    ("users",)              key = user id    {"name": "Jana"}
    ("chats", user_id)      key = chat id    {"title": "Hi! I live in Brno ..."}
    ("memories", user_id)   key = a uuid     {"fact": "has a dog called Rex", "chat_id": "...", "learned_at": "..."}

Only the third one is the long-term memory. The first two are the app's own
lists: who can log in, and which chats a user has.

WRITE - after every user message, the memory manager (one more model call)
        reads the message and the saved facts, and proposes changes: add,
        update, delete. Code checks every change and writes the store.
READ  - agent.py puts every saved fact into the system prompt.
"""

import uuid
from datetime import datetime, timezone
from typing import Literal

from langgraph.store.base import BaseStore, Item
from pydantic import BaseModel, Field

from model import llm

USERS = ("users",)


def chats(user_id: str) -> tuple[str, ...]:
    return ("chats", user_id)


def memories(user_id: str) -> tuple[str, ...]:
    # one drawer per user: ("memories", "jana") never sees ("memories", "petr")
    return ("memories", user_id)


async def saved_facts(store: BaseStore, user_id: str) -> list[Item]:
    # search() returns only 10 items by default - ask for all of them
    items = await store.asearch(memories(user_id), limit=1000)
    return sorted(items, key=lambda item: item.value["learned_at"])


# --- the memory manager -------------------------------------------------------


class Change(BaseModel):
    """One change to the saved facts."""

    action: Literal["add", "update", "delete"]
    fact: str = Field(
        description="the fact about the user: a short phrase, third person, no name - "
        "for example 'has a dog called Rex'. For delete: the saved fact"
    )
    old_id: str = Field(
        description="for update and delete: the id of the saved fact, like f2. For add: an empty string"
    )


class MemoryUpdate(BaseModel):
    """The changes to the user's saved facts."""

    changes: list[Change] = Field(description="empty when the message has no fact worth saving")


MANAGER_PROMPT = """You manage the long-term memory of a personal assistant.

Saved facts about the user:
{facts}

The assistant's last message (only to understand the user): {last_reply}
The user's newest message: {message}

Return the changes to the saved facts:
- add: a new fact about the user's life - family, pets, home, work, car, hobbies, food, health, plans, likes
- update: a saved fact has a new value (a new car, a new home) or more detail - give its id and the whole new fact. Use one update, not a delete and an add.
- delete: a saved fact is no longer true, and the message gives no new value for it
Write each fact as a short phrase in third person, without the user's name.
Questions, greetings and small talk are not facts. Never add a fact that is already saved."""

# The schema goes to the model as a tool, and the model must call it. On the local
# model, method="json_schema" mixed up the fields ("fact": "f2"); this did not.
manager = llm.with_structured_output(MemoryUpdate, method="function_calling")


async def update_memory(
    store: BaseStore, user_id: str, chat_id: str, message: str, last_reply: str
) -> list[dict]:
    """Run the memory manager on one user message. Returns what changed, for the UI."""
    saved = await saved_facts(store, user_id)
    # the model sees short ids (f1, f2 ...), never the store keys
    by_id = {f"f{i}": item for i, item in enumerate(saved, start=1)}
    facts = "\n".join(f"{short}: {item.value['fact']}" for short, item in by_id.items())
    proposal = await manager.ainvoke(
        MANAGER_PROMPT.format(
            facts=facts or "- nothing yet",
            last_reply=last_reply or "(none - a new chat)",
            message=message,
        )
    )

    # The model proposes, code decides: an unknown id, an empty fact or a fact
    # that is already saved changes nothing.
    known = {item.value["fact"].lower() for item in saved}
    deleted: set[str] = set()
    applied = []
    for change in proposal.changes if proposal else []:
        fact = change.fact.strip()
        old = by_id.get(change.old_id.strip())
        if old and old.key in deleted:
            continue
        if change.action == "delete":
            if old:
                await store.adelete(memories(user_id), old.key)
                deleted.add(old.key)
                applied.append({"type": "memory", "action": "delete", "fact": old.value["fact"]})
            continue
        if not fact or fact.lower() in known:
            continue
        if change.action == "update" and old:
            # the same key, and our own learned_at: on a put, SqliteStore replaces the
            # whole row (a new created_at), PostgresStore keeps the old created_at
            value = {"fact": fact, "chat_id": chat_id, "learned_at": old.value["learned_at"], "previous": old.value["fact"]}
            await store.aput(memories(user_id), old.key, value)
            applied.append({"type": "memory", "action": "update", "fact": fact, "old": old.value["fact"]})
        else:  # add - and an update whose id the model made up
            value = {"fact": fact, "chat_id": chat_id, "learned_at": datetime.now(timezone.utc).isoformat()}
            await store.aput(memories(user_id), str(uuid.uuid4()), value)
            applied.append({"type": "memory", "action": "add", "fact": fact})
        known.add(fact.lower())
    return applied
