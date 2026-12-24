"""A personal assistant that remembers - short-term AND long-term.

    short-term   the checkpointer keeps the messages of one chat (thread_id).
                 Inside a chat, "it" and "that car" mean something.
    long-term    the store keeps facts about the user (a namespace per user).
                 A new chat still knows the name of the dog.

Here the agent only READS long-term memory: the remembered_facts middleware
puts the user's facts into the system prompt. Writing is a separate step after
the reply - see memory.py.

Building blocks: runtime context (lesson 14), short-term memory (lesson 15),
long-term memory (lesson 16), structured output (lesson 13, in memory.py).

One agent, two doors: main.py (the terminal) and server.py (the web UI).
"""

from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt

from memory import saved_facts
from model import llm


@dataclass
class Context:
    user_id: str  # who is talking - the app knows it (the login), the model does not
    name: str


SYSTEM_PROMPT = (
    "You are Pal, a friendly personal assistant. You talk to {name}. "
    "Answer in 1-3 short sentences. "
    "Use what you remember about {name} (the list below) when it helps. "
    "If you do not know a fact about the user, say so. Never invent one. "
    # without this line the reply said "I've added that to my memory" - but the
    # reply comes BEFORE the memory manager runs, and the manager can skip a fact
    "Never talk about your memory: do not say that you saved, noted, added or will remember something."
)


@dynamic_prompt
async def remembered_facts(request: ModelRequest) -> str:
    # READ long-term memory: before every model call, every saved fact goes into
    # the prompt. Fine for tens of facts. For hundreds, put only the relevant
    # ones in (semantic search - lesson 16, 3_semantic_search.py).
    user = request.runtime.context
    items = await saved_facts(request.runtime.store, user.user_id)
    facts = "\n".join(f"- {item.value['fact']}" for item in items) or "- nothing yet"
    return SYSTEM_PROMPT.format(name=user.name) + f"\n\nWhat you remember about {user.name}:\n{facts}"


def build_agent(checkpointer, store):
    """main.py passes RAM versions, server.py SQLite or Postgres ones."""
    return create_agent(
        model=llm,
        tools=[],
        middleware=[remembered_facts],
        context_schema=Context,
        checkpointer=checkpointer,  # short-term: the messages of every chat
        store=store,  # long-term: the facts of every user
    )
