"""Two agents, one shared memory - handover by SHARING a backend.

Both agents get the same CompositeBackend layout:

    /memories/...   -> the SAME StoreBackend (same store, same namespace)
    everything else -> its OWN StateBackend (private scratchpad)

Nothing is copied. Whatever one agent writes under /memories/ the other agent
reads on its next turn, in a different conversation. Everything outside
/memories/ stays private to the agent that wrote it.

This is the pattern behind "the support bot already knows what the onboarding
bot learned about me".
"""

from langgraph.store.memory import InMemoryStore

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, StateBackend, StoreBackend
from helpers import run, show_state_files, show_store_files, title
from model import get_model

llm = get_model()

# ONE store, ONE namespace = one shared drawer. Two agents, two backend
# objects - but both point at the same drawer, so they see the same files.
store = InMemoryStore()
MEMORIES = ("memories", "lukas")


def shared_memory_backend() -> CompositeBackend:
    """Private scratchpad + the shared /memories/ drawer."""
    return CompositeBackend(
        default=StateBackend(),
        routes={"/memories/": StoreBackend(store=store, namespace=lambda _rt: MEMORIES)},
    )


onboarding = create_deep_agent(
    model=llm,
    backend=shared_memory_backend(),
    system_prompt=(
        "You are the onboarding agent. Facts about the user go under /memories/. "
        "Your own drafts go outside /memories/. "
        "Always use exactly the file path the user asks for. "
        "Answer in one short sentence."
    ),
)

support = create_deep_agent(
    model=llm,
    backend=shared_memory_backend(),
    system_prompt=(
        "You are the support agent. You look up what you know about the user "
        "in /memories/ before you answer. New facts you learn also go under "
        "/memories/. Always use exactly the file path the user asks for. "
        "Answer in one short sentence."
    ),
)

# --- 1. Agent A writes one shared file and one private file -----------------
title("1) The onboarding agent saves a memory AND a private draft")

result = run(
    onboarding,
    "My name is Lukas, I use a MacBook and I work with Python. "
    "Save those facts to /memories/profile.md, and write your own private "
    "draft of the welcome email to /draft.md.",
)
show_state_files(result)
show_store_files(store, MEMORIES)

# --- 2. Agent B never met the user, but knows him ---------------------------
# Separate agent, separate conversation, no shared messages and no copying.
title("2) The support agent reads the memory the onboarding agent wrote")

run(support, "Read /memories/profile.md. What do you know about me?")

# --- 3. The private scratchpad did not cross --------------------------------
title("3) The draft stayed private - it was never in /memories/")

run(support, "Read /draft.md. If the file does not exist, answer exactly: NOT FOUND")

# --- 4. Memory flows both ways ----------------------------------------------
title("4) The support agent writes back, and the onboarding agent sees it")

run(
    support,
    "I have a problem: my Python install is broken. "
    "Save this open issue to /memories/issue.md.",
)
show_store_files(store, MEMORIES)

run(onboarding, "Read /memories/issue.md. What problem does the user have?")

print(
    "\nTakeaway: a shared backend is a live channel between agents. "
    "Route only what must be shared into it - and remember that two agents "
    "writing the same path means last write wins."
)
