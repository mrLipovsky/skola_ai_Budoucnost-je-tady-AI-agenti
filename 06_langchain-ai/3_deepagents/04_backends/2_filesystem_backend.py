"""FilesystemBackend - REAL files on your disk.

The agent's file tools now read and write the folder ./workspace. The files
stay there after the process ends, and you can open them in your editor.

WARNING: this backend gives the agent real disk access. Point root_dir at a
dedicated folder, and keep virtual_mode=True so "/" for the agent means the
workspace root and nothing above it.
"""

from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from helpers import run, show_disk_files, title
from model import get_model

WORKSPACE = Path(__file__).parent / "workspace"
WORKSPACE.mkdir(exist_ok=True)

# A file WE create. The agent reads the same folder, so this is the handover
# point between a human (or any other program) and the agent.
(WORKSPACE / "inbox.txt").write_text("Order 1042 arrived damaged. Customer: Petra.\n")

llm = get_model()

agent = create_deep_agent(
    model=llm,
    # virtual_mode=True: "/" for the agent = ./workspace on disk.
    # Path traversal ("..", "~", /etc/passwd) is blocked.
    backend=FilesystemBackend(root_dir=WORKSPACE, virtual_mode=True),
    system_prompt=(
        "You are an office assistant working in a folder of real files. "
        "Use ls, read_file and write_file. Answer in one short sentence."
    ),
)

# --- 1. The agent reads a file it did not create ----------------------------
title("1) The agent reads a real file that we put on disk")

run(agent, "List the files in / and then read /inbox.txt. Tell me what it says.")

# --- 2. The agent writes a real file ----------------------------------------
title("2) write_file creates a real file in ./workspace")

run(agent, "Write a one sentence reply to Petra into /reply.txt.")
show_disk_files(WORKSPACE)

# --- 3. A new conversation still sees it ------------------------------------
# No checkpointer and no store here. The disk is the only thing that persists,
# and it also survives restarts of this script.
title("3) A NEW conversation still sees the file - the disk persists")

run(agent, "Read /reply.txt and tell me the sentence in it.")

print(
    "\nTakeaway: FilesystemBackend is the bridge to the outside world. "
    f"Open {WORKSPACE.name}/ in your editor - the files are really there."
)
