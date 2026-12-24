"""StoreBackend - a key/value store that outlives the conversation.

Files go into a LangGraph BaseStore instead of state or disk. The store is
shared by every thread, so a SECOND, completely fresh conversation still finds
what the first one wrote. This is long-term memory.

The `namespace` splits the store into separate drawers - one per user, per
tenant, per agent. Two namespaces never see each other.
"""

from langgraph.store.memory import InMemoryStore

from deepagents import create_deep_agent
from deepagents.backends import StoreBackend
from helpers import run, show_store_files, title
from model import get_model

SYSTEM_PROMPT = (
    "You are a personal assistant with a long-term memory. "
    "Save facts about the user with write_file into /profile.md. "
    "Read /profile.md when you are asked what you know. "
    "Answer in one short sentence."
)

llm = get_model()

# InMemoryStore lives in RAM, so it dies with this process. Everything below
# works the same with a real store (PostgresStore, or the LangGraph platform
# store) - only that one line changes, and then memory survives restarts too.
store = InMemoryStore()

# The namespace factory gets the LangGraph Runtime, so in a real app you would
# read the user id from it, e.g. lambda rt: ("memories", rt.context.user_id).
LUKAS = ("memories", "lukas")
PETRA = ("memories", "petra")

agent = create_deep_agent(
    model=llm,
    backend=StoreBackend(store=store, namespace=lambda _rt: LUKAS),
    system_prompt=SYSTEM_PROMPT,
)

# --- 1. Conversation one writes a memory ------------------------------------
title("1) Conversation 1 - the agent saves what it learned")

run(
    agent,
    "My name is Lukas and my favorite language is Python. Save that to /profile.md.",
)
show_store_files(store, LUKAS)

# --- 2. Conversation two is fresh, but the memory is there ------------------
# No checkpointer, no shared messages, no thread_id. The store is the only link.
title("2) Conversation 2 - fresh messages, and the agent still knows you")

run(agent, "Read /profile.md. What is my name and my favorite language?")

# --- 3. Another namespace is another drawer ---------------------------------
title("3) A second user gets a different namespace - and sees nothing")

petra_agent = create_deep_agent(
    model=llm,
    backend=StoreBackend(store=store, namespace=lambda _rt: PETRA),
    system_prompt=SYSTEM_PROMPT,
)

run(petra_agent, "Read /profile.md. If the file does not exist, answer exactly: NOT FOUND")
show_store_files(store, PETRA)

print(
    "\nTakeaway: StoreBackend = memory across conversations. "
    "The namespace is your isolation boundary - get it wrong and user A "
    "reads user B's notes."
)
