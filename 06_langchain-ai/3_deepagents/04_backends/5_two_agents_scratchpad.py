"""Two agents, one scratchpad - handover by COPY.

Files in a StateBackend are plain data: a dict of path -> file. So you can take
the files out of agent A's result and pass them into agent B's invoke as the
starting filesystem. Agent B then reads them with read_file as if it had
written them itself.

Why copy instead of sharing a store? Because you choose what crosses the line.
Here the researcher keeps a private scratch file, and only the notes travel.
"""

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from helpers import run, show_state_files, title
from model import get_model

llm = get_model()

# Two SEPARATE agents. They share no messages and no state - only the files we
# hand over. Each one has its own context window.
researcher = create_deep_agent(
    model=llm,
    backend=StateBackend(),
    system_prompt=(
        "You are a researcher. You write your findings to files with write_file. "
        "Answer in one short sentence."
    ),
)

writer = create_deep_agent(
    model=llm,
    backend=StateBackend(),
    system_prompt=(
        "You are a technical writer. You read notes from files with read_file "
        "and turn them into short articles. Answer in one short sentence."
    ),
)

# --- 1. Agent A fills its scratchpad ----------------------------------------
title("1) The researcher writes two files into its own state")

result = run(
    researcher,
    "Write two files. "
    "First /notes.md with 3 bullet points about what LangGraph is. "
    "Second /scratch.md with your private reminder 'check sources later'.",
)
show_state_files(result)

# --- 2. We hand over ONE file -----------------------------------------------
# This is the whole trick: result["files"] is a normal dict, so we filter it
# and pass it as the "files" input of the next agent.
handover = {path: data for path, data in result.get("files", {}).items() if "notes" in path}
print(f"\n  handing over: {list(handover)}")

title("2) The writer starts with the researcher's notes already in place")

writer_result = run(
    writer,
    "Read /notes.md. Then write a 3 sentence article based on it to /article.md.",
    files=handover,
)
show_state_files(writer_result)

# --- 3. What we did not hand over stays private -----------------------------
title("3) The private scratch file never crossed - the writer cannot see it")

run(
    writer,
    "Read /scratch.md. If the file does not exist, answer exactly: NOT FOUND",
    files=handover,
)

print(
    "\nTakeaway: state files are data you control. "
    "Copy them between agents to hand over work AND to limit what the next "
    "agent gets to see."
)
