"""The pieces of long-term memory, shared by every script in this lesson.

    WRITE  remember            a tool. The model calls it when it hears a fact.
    READ   all_memories        a middleware. Before every model call, it puts
           relevant_memories   the user's facts into the system prompt.

Neither piece gets the store as an argument. The agent hands it over through
the runtime (create_agent(store=...)), together with the context
(agent.invoke(..., context=Context(user_id=...))). So the same tool serves
every user, and every user gets their own drawer in the store.
"""

from dataclasses import dataclass
from uuid import uuid4

from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.tools import ToolRuntime, tool

SYSTEM_PROMPT = (
    "You are a friendly personal assistant. Answer in one short sentence. "
    "Use the facts you remember about the user (listed below) in your answers. "
    "When the user tells you a NEW fact about themselves, call the remember tool "
    "once for every new fact. Do not ask, just call it. Never save a fact that "
    "is already in the list. "
    "If you do not know a fact about the user, say so. Never invent one."
)


@dataclass
class Context:
    user_id: str  # who is talking. Your app knows it (login, session) - the model does not


def namespace(user_id: str) -> tuple[str, ...]:
    # one drawer per user: ("memories", "jana") never sees ("memories", "petr")
    return ("memories", user_id)


@tool
def remember(fact: str, runtime: ToolRuntime[Context]) -> str:
    """Save one fact about the user for all future conversations.

    Args:
        fact: one short fact, for example "has a dog called Rex".
    """
    # runtime is filled in by the agent - the model sees only the `fact` argument
    runtime.store.put(namespace(runtime.context.user_id), str(uuid4()), {"fact": fact})
    return f"Saved: {fact}"


def _with_facts(items) -> str:
    facts = "\n".join(f"- {item.value['fact']}" for item in items) or "- nothing yet"
    return f"{SYSTEM_PROMPT}\n\nWhat you remember about this user:\n{facts}"


@dynamic_prompt
def all_memories(request: ModelRequest) -> str:
    # every fact of the user goes into the prompt - simple, but it grows with every fact
    items = request.runtime.store.search(namespace(request.runtime.context.user_id), limit=100)
    return _with_facts(items)


@dynamic_prompt
def relevant_memories(request: ModelRequest) -> str:
    # only the 3 facts closest in meaning to the newest user message.
    # Needs a store with an embedding index (see 3_semantic_search.py). Without
    # one, the store ignores `query` and returns the first 3 facts it finds.
    question = next(m.text for m in reversed(request.messages) if m.type == "human")
    items = request.runtime.store.search(
        namespace(request.runtime.context.user_id), query=question, limit=3
    )
    return _with_facts(items)
