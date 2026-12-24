"""CompositeBackend - one filesystem, three storage engines.

The agent sees a single tree. CompositeBackend looks at the path prefix and
sends each write to a different backend:

    /memories/...   -> StoreBackend       (long-term, across conversations)
    /workspace/...  -> FilesystemBackend  (real files on disk)
    everything else -> StateBackend       (scratchpad, dies with the thread)

This is how a real assistant is wired: cheap scratch space by default, an
explicit place for things it must remember, and a real folder for deliverables.
"""

from pathlib import Path

from langgraph.store.memory import InMemoryStore

from deepagents import create_deep_agent
from deepagents.backends import (
    CompositeBackend,
    FilesystemBackend,
    StateBackend,
    StoreBackend,
)
from helpers import run, show_disk_files, show_state_files, show_store_files, title
from model import get_model

WORKSPACE = Path(__file__).parent / "workspace"
WORKSPACE.mkdir(exist_ok=True)

store = InMemoryStore()
MEMORIES = ("memories", "lukas")

backend = CompositeBackend(
    # Routes are matched longest prefix first. A prefix must start and end
    # with "/". The prefix is stripped before the routed backend sees the
    # path: /memories/profile.md arrives in the store as /profile.md.
    default=StateBackend(),
    routes={
        "/memories/": StoreBackend(store=store, namespace=lambda _rt: MEMORIES),
        "/workspace/": FilesystemBackend(root_dir=WORKSPACE, virtual_mode=True),
    },
)

llm = get_model()

agent = create_deep_agent(
    model=llm,
    backend=backend,
    system_prompt=(
        "You are a personal assistant. Follow these storage rules exactly:\n"
        "- facts about the user you must remember -> /memories/<name>.md\n"
        "- documents the user asked for -> /workspace/<name>.md\n"
        "- your own temporary notes -> /<name>.md\n"
        "Use write_file for each one. Answer in one short sentence."
    ),
)

# --- 1. One turn, three destinations ----------------------------------------
title("1) One turn writes three files - each one lands somewhere else")

result = run(
    agent,
    "My name is Lukas and I work with Python. "
    "Do all three of these: "
    "1) save what you learned about me to /memories/profile.md, "
    "2) write a 2 sentence welcome letter for me to /workspace/letter.md, "
    "3) write your own scratch note about this task to /scratch.md.",
)

show_state_files(result)
show_store_files(store, MEMORIES)
show_disk_files(WORKSPACE)

# --- 2. A fresh conversation: two of the three survive ----------------------
title("2) A NEW conversation - the scratch note is gone, the rest is not")

run(
    agent,
    "Do not write anything. Read /memories/profile.md, /workspace/letter.md and "
    "/scratch.md, and tell me for each one if it exists or not.",
)

print(
    "\nTakeaway: pick the lifetime per path, not per agent. "
    "The model only sees paths - the routing table is your decision."
)
