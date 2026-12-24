"""StateBackend - the default backend.

Files live in the agent's LangGraph state. Nothing touches your disk.
Lifetime = ONE conversation (one thread). This is the agent's scratchpad.
"""

from langgraph.checkpoint.memory import InMemorySaver

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from helpers import run, show_state_files, title
from model import get_model

SYSTEM_PROMPT = (
    "You are a note taking assistant. You keep your working notes as files. "
    "Use write_file and read_file. Answer in one short sentence."
)

llm = get_model()

# StateBackend() is exactly what create_deep_agent uses when you pass no backend.
agent = create_deep_agent(
    model=llm,
    backend=StateBackend(),
    system_prompt=SYSTEM_PROMPT,
)

# --- 1. The file lands in state, not on disk --------------------------------
title("1) write_file -> the file appears in the agent state")

result = run(
    agent,
    "Write this exact sentence to /notes.md: 'Backends decide where files live.'",
)
show_state_files(result)

# --- 2. A new invoke starts from empty state --------------------------------
# There is no checkpointer here, so nothing carries over between invokes.
title("2) A NEW invoke starts with an empty filesystem - the note is gone")

run(agent, "Read /notes.md. If the file does not exist, answer exactly: NOT FOUND")

# --- 3. A checkpointer keeps state alive inside one thread ------------------
# The checkpointer saves the whole state (messages AND files) per thread_id.
title("3) With a checkpointer the file survives inside ONE thread")

agent_with_memory = create_deep_agent(
    model=llm,
    backend=StateBackend(),
    system_prompt=SYSTEM_PROMPT,
    checkpointer=InMemorySaver(),
)

thread_a = {"configurable": {"thread_id": "thread-a"}}
thread_b = {"configurable": {"thread_id": "thread-b"}}

run(agent_with_memory, "Write 'Hello from thread A' to /notes.md.", config=thread_a)
run(
    agent_with_memory,
    "Read /notes.md and tell me the sentence in it.",
    config=thread_a,
)

# --- 4. Another thread is a different filesystem ----------------------------
title("4) Another thread does NOT see the file - state never crosses threads")

run(
    agent_with_memory,
    "Read /notes.md. If the file does not exist, answer exactly: NOT FOUND",
    config=thread_b,
)

print(
    "\nTakeaway: StateBackend is a scratchpad. It is fast, private and free, "
    "but it dies with the thread. Use it for intermediate work."
)
