# 15 · Agent short-term memory — checkpointer + `thread_id`

The model has no memory. Every call starts from the messages you send. So
"memory" in an agent is only this: **save the message list, and send it again
next time.**

`create_agent` builds a LangGraph graph. Give it a **checkpointer** and it saves
the whole agent state (all messages) after every step, under a **`thread_id`**.
Call it again with the same `thread_id` and the agent continues the same
conversation.

```python
from langgraph.checkpoint.memory import InMemorySaver

agent = create_agent(model=llm, tools=[], checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": "jana"}}   # one conversation
agent.invoke({"messages": [{"role": "user", "content": "Hi, I am Jana."}]}, config=config)
agent.invoke({"messages": [{"role": "user", "content": "What is my name?"}]}, config=config)
# -> "Your name is Jana."  We sent ONLY the new message. The checkpointer added the rest.
```

## Short-term vs long-term memory

LangChain has two kinds of memory. This lesson is the first one.

| | Short-term (this lesson) | Long-term (lesson 16) |
|---|---|---|
| What it holds | the messages of one conversation | facts about a user, as JSON |
| Address | `thread_id` | `namespace` + `key` |
| `create_agent` argument | `checkpointer=` | `store=` |
| A new conversation | starts empty | still sees every fact |

## The scripts

| File | What it shows |
|---|---|
| `1_in_memory.py` | `InMemorySaver` + `thread_id`, in 5 steps (table below) |
| `2_sqlite.py` | `SqliteSaver` writes to `memory.sqlite`. Run it twice: the second process remembers |
| `3_postgres.py` | `PostgresSaver`: two app workers share one memory, then `delete_thread()` forgets |
| `4_summarize.py` | `SummarizationMiddleware` keeps a long thread small and keeps the facts |
| `chat.py` | chat yourself, with `--saver memory`, `sqlite` or `postgres` |

The agent code is the same in every script. Only the checkpointer changes.

### `1_in_memory.py` — the 5 steps

| # | Step | What the agent says |
|---|---|---|
| 1 | No checkpointer. Tell it your name, then ask for it. | "I do not know your name." |
| 2 | `InMemorySaver` + `thread_id="jana"`. Same two messages. | "Your name is Jana and your dog is Rex." |
| 3 | Ask on `thread_id="petr"`, then again on `"jana"`. | Petr: "I do not know." Jana: "You live in Brno." |
| 4 | `agent.get_state(config)` — look inside the memory. | 6 messages, 9 checkpoints |
| 5 | A new `InMemorySaver()` = the app restarted. | "I do not know your name." |

### `2_sqlite.py` — survives a restart

```python
from langgraph.checkpoint.sqlite import SqliteSaver

with SqliteSaver.from_conn_string("memory.sqlite") as checkpointer:
    agent = create_agent(model=llm, tools=[], checkpointer=checkpointer)
```

Run 1 tells the agent who Jana is. Run 2 is a new process, and it answers
"Your name is Jana and your dog's name is Rex." The file has two tables,
`checkpoints` and `writes`. `uv run 2_sqlite.py --forget` deletes the thread.

### `3_postgres.py` — one memory for many workers

A file lives on one machine. In production you run several copies of the app,
and the next message of a chat can land on any of them. So the script opens
two `PostgresSaver` connections, one per "worker". Worker A gets the first
message, worker B gets the second one and knows Jana.

```python
from langgraph.checkpoint.postgres import PostgresSaver

with PostgresSaver.from_conn_string(POSTGRES_URL) as checkpointer:
    checkpointer.setup()          # creates the tables - Postgres does NOT do it by itself
    agent = create_agent(model=llm, tools=[], checkpointer=checkpointer)
```

Then it calls `delete_thread("jana")`, and the next answer is "I do not know
your name or your dog's name." That is your "forget me" button.

### `4_summarize.py` — keep a long thread small

The agent sends the whole thread to the model on every turn. A long chat costs
more tokens on every turn, and one day it does not fit the context window.

```python
from langchain.agents.middleware import SummarizationMiddleware

SummarizationMiddleware(
    model=llm,                 # the summarizer - a smaller model is fine
    trigger=("messages", 8),   # when the thread has 8 messages or more ...
    keep=("messages", 4),      # ... summarize all but the newest 4
    summary_prompt=SUMMARY_PROMPT,
)
```

Before each model call, the middleware checks the size. When it is too big, it
summarizes the old messages, **deletes them from the saved state**, and puts
one summary message in their place. The default `summary_prompt` is written for
coding agents (files, next steps), so the script gives its own: "keep every
fact about the user". The prompt must contain `{messages}`.

## Run

Same local model as lessons 01–30: `unsloth/gemma-4-E4B-it-qat-GGUF` in
Unsloth Studio on `http://localhost:8888/v1`, with `UNSLOTH_API_KEY` in `.env`
(see `.env.example`) or in your shell.

`3_postgres.py` and `chat.py --saver postgres` need Postgres. The
`docker-compose.yml` here starts one on **host port 5436** (5432–5435 and 5439
are used by other lessons). Lesson 16 uses the same container.

```bash
uv sync
docker --context podman compose up -d   # plain "docker compose" if Docker Desktop runs

uv run 1_in_memory.py
uv run 2_sqlite.py && uv run 2_sqlite.py
uv run 3_postgres.py
uv run 4_summarize.py
uv run chat.py --saver sqlite
```

Good test for `chat.py`: tell it your favourite colour, quit, start it again
with the same `--saver`, and ask. `memory` forgets, `sqlite` and `postgres`
remember. Inside one run: `/thread work` gives an empty chat, `/thread main`
goes back, `/history` shows the memory, `/forget` deletes the thread.

## What to remember

- **`thread_id` = one conversation.** Use a chat id or a ticket number.
  Threads never see each other. A `thread_id` is global, so if two users can
  pick the same name, put the user id in it (`"jana-main"`).
- **Send only the new message.** The `messages` key in the agent state appends
  new messages to the saved ones. If you send the whole history again, the
  agent stores it twice.
- **Pick the checkpointer by where the app runs.** The agent code stays the same:

  | Checkpointer | Package | Use it for |
  |---|---|---|
  | `InMemorySaver` | `langgraph` (built in) | demos, tests, one process |
  | `SqliteSaver` | `langgraph-checkpoint-sqlite` | one machine, survives a restart |
  | `PostgresSaver` | `langgraph-checkpoint-postgres` | production, many workers |

- **`PostgresSaver` needs `setup()`** once per database. It is safe to call on
  every start. `SqliteSaver` creates its tables by itself.
- **`delete_thread(thread_id)`** removes every checkpoint of a conversation.
  All three checkpointers above have it.
- **Memory grows with every turn.** Three ways to keep it small:

  | Way | How | You lose |
  |---|---|---|
  | Summarize | `SummarizationMiddleware` (`4_summarize.py`) | details, not the facts |
  | Trim | a `@before_model` middleware that keeps the last N messages | everything older |
  | Clear tool output | `ContextEditingMiddleware` (lesson 20, `4_context.py`) | old tool results |

- **One thread is not enough to know a user.** A new `thread_id` starts empty.
  To remember "Jana is vegetarian" in every chat, you need long-term memory: a
  **store**. That is lesson 16.
- **The same checkpointer makes human-in-the-loop work** (lesson 30): the agent
  pauses, the state waits in the checkpointer, and `Command(resume=...)`
  continues the same thread.

## What we saw

Measured on 2026-10-23 with Gemma 4 E4B on this Mac, every script 2 times or
more. All answers were right in every run.

| Script | Time | Notes |
|---|---|---|
| `1_in_memory.py` | 2.5–6.8 s | steps 1, 3 and 5 say "I do not know", as they must |
| `2_sqlite.py` | 2.0 s, then 0.7 s | 3 checkpoints per turn (no tools) |
| `3_postgres.py` | 0.9–3.7 s | after 2 turns: 6 rows each in `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` |
| `4_summarize.py` | 10.4–20.4 s | the summaries are the extra model calls |

In `4_summarize.py` the saved thread went 2 → 4 → 6 → 8 → **6** → 8 → **6**
messages. It shrank twice, at turns 5 and 7. The second summary also
summarized the first one, so facts from turn 1 survived both. The last answer,
"Your dog is Rex, and he will be looked after by your brother Tomas", needs
facts from turn 1 and turn 5. Without the middleware the thread would hold 14
messages.

The system prompt line "If you do not know something about the user, say so.
Never guess." keeps the empty-memory answers honest: the agent says it does not
know instead of inventing a name.
