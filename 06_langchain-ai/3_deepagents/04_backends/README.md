# 4 — Backends

A deep agent always has the same file tools (`ls`, `read_file`, `write_file`,
`edit_file`, `glob`, `grep`). The **backend** decides where the bytes really
go — and therefore **how long a file lives** and **who else can see it**.

The model never knows the difference. It only writes to `/notes.md`. You decide
if that is a scratch note, a real file on your disk, or a memory that another
agent will read tomorrow.

| Backend | Storage | Lives for | Shared with |
| --- | --- | --- | --- |
| `StateBackend` (default) | LangGraph agent state | one thread | nobody |
| `FilesystemBackend` | real files on disk | forever | anything on that machine |
| `StoreBackend` | LangGraph `BaseStore` | across conversations | every agent on the same store + namespace |
| `CompositeBackend` | routes by path prefix | mixed | mixed |

## The demos

Run them in order. Each file is a small, complete story.

| File | What it shows |
| --- | --- |
| `1_state_backend.py` | The scratchpad. A file lands in state, a new invoke starts empty, a checkpointer keeps it alive inside **one** thread, another thread sees nothing. |
| `2_filesystem_backend.py` | Real files. The agent reads a file **you** put in `./workspace`, writes a new one, and it is still there in the next conversation and after a restart. |
| `3_store_backend.py` | Long-term memory. Conversation 2 has no shared messages with conversation 1, but still knows your name. A second `namespace` sees nothing. |
| `4_composite_backend.py` | One turn writes three files. `/memories/…` goes to the store, `/workspace/…` to disk, everything else to state. The next conversation finds two of the three. |
| `5_two_agents_scratchpad.py` | **Handover by copy.** Agent A's `result["files"]` is a plain dict — filter it and pass it as agent B's starting filesystem. The file you do not pass stays private. |
| `6_two_agents_memory.py` | **Handover by sharing.** Two agents, one store namespace under `/memories/`, private state everywhere else. What one writes, the other reads — in both directions. |

## Two agents: copy or share?

This is the real lesson. There are two ways to move work between agents, and
they answer different questions.

| | Copy (`5_two_agents_scratchpad.py`) | Share (`6_two_agents_memory.py`) |
| --- | --- | --- |
| Mechanism | pass `files={...}` on `invoke` | both agents point at the same store + namespace |
| Who decides what crosses | **you**, per handover | the path prefix, once |
| When B sees a change | only when you hand it over | on its next turn |
| Good for | a pipeline: research → write → review | a team that must stay in sync, memory across sessions |

Both keep the **context windows separate**. The second agent reads a file; it
never sees the first agent's messages or tool calls.

## Things that bite

- `InMemoryStore` is memory. It dies with the process. Swap it for a
  `PostgresStore` (or the LangGraph platform store) and the same code keeps
  memories across restarts.
- The `namespace` is your isolation boundary. `("memories", user_id)` per user.
  Get it wrong and user A reads user B's notes. In a real app read the id from
  the runtime: `namespace=lambda rt: ("memories", rt.context.user_id)`.
- `FilesystemBackend` gives the agent **real disk access** under `root_dir`.
  Keep `virtual_mode=True` (it blocks `..`, `~` and absolute paths outside the
  root) and point it at a dedicated folder. Never at your home directory.
- Two agents that share a backend can overwrite each other. Same path = last
  write wins. There is no locking.
- In `CompositeBackend` a route prefix must start and end with `/`, and the
  prefix is stripped before the routed backend sees the path
  (`/memories/profile.md` is stored as `/profile.md` inside the namespace).
  Error messages come from the routed backend, so a missing
  `/memories/profile.md` is reported as `File '/profile.md' not found`.
- A small local model likes to rename your files. If a demo must write to an
  exact path, say so in the system prompt ("use exactly the file path the user
  asks for") — `6_two_agents_memory.py` does.

## Run

```bash
uv run 1_state_backend.py
uv run 2_filesystem_backend.py
uv run 3_store_backend.py
uv run 4_composite_backend.py
uv run 5_two_agents_scratchpad.py
uv run 6_two_agents_memory.py
```

`workspace/` is created by the demos and is git-ignored. Delete it any time.
