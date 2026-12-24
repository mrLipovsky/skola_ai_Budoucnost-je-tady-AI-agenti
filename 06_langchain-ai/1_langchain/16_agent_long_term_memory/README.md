# 16 · Agent long-term memory — a store + `namespace`

Lesson 15 gave the agent short-term memory: the checkpointer saves the
messages of **one thread**. Start a new thread and the agent knows nothing.

Long-term memory is a **store**: JSON documents (facts) saved per user.
It is not tied to any thread, so every conversation of that user can read it.

| | Short-term (lesson 15) | Long-term (this lesson) |
|---|---|---|
| What it holds | the messages of one conversation | facts about a user, as JSON |
| Address | `thread_id` | `namespace` + `key` |
| `create_agent` argument | `checkpointer=` | `store=` |
| How the agent gets it | by itself, it is the agent state | a tool or a middleware reads it |
| In RAM / SQLite / Postgres | `InMemorySaver` / `SqliteSaver` / `PostgresSaver` | `InMemoryStore` / `SqliteStore` / `PostgresStore` |

An agent usually has both: the store knows **who** Jana is, the checkpointer
knows **what** she said five minutes ago.

## How the agent reaches the store

The store does not reach the model by itself. It travels in the runtime from
lesson 14, next to the context. Two small pieces do the work, both in
`memory_tools.py`:

```python
@dataclass
class Context:
    user_id: str                       # your app knows it (login), the model does not

@tool
def remember(fact: str, runtime: ToolRuntime[Context]) -> str:
    """Save one fact about the user for all future conversations."""
    runtime.store.put(("memories", runtime.context.user_id), str(uuid4()), {"fact": fact})
    return f"Saved: {fact}"            # WRITE - the model decides when

@dynamic_prompt
def all_memories(request: ModelRequest) -> str:
    items = request.runtime.store.search(("memories", request.runtime.context.user_id), limit=100)
    return SYSTEM_PROMPT + "\n\nWhat you remember about this user:\n" + ...
                                       # READ - before every model call

agent = create_agent(
    model=llm,
    tools=[remember],
    middleware=[all_memories],
    context_schema=Context,
    checkpointer=InMemorySaver(),      # short-term
    store=InMemoryStore(),             # long-term
)

agent.invoke(
    {"messages": [{"role": "user", "content": "I am vegetarian."}]},
    config={"configurable": {"thread_id": "monday"}},   # which conversation
    context=Context(user_id="jana"),                    # whose facts
)
```

- **`runtime`** is filled in by the agent. The model sees only `fact`.
- **`context=`** goes in on every call. The tool and the middleware read the
  user id from it, so one agent serves every user.
- **The namespace** `("memories", user_id)` is the wall between users. Get it
  wrong and Petr reads Jana's facts.

## The scripts

| File | What it shows |
|---|---|
| `1_store_basics.py` | the store alone: `put`, `get`, `search`, `delete`, namespaces. No model |
| `2_agent_remembers.py` | Monday: Jana tells facts. Friday: a new, empty thread still knows them. Petr knows nothing |
| `3_semantic_search.py` | an embedding index: only the 3 facts closest to the question go into the prompt |
| `4_postgres.py` | `PostgresSaver` + `PostgresStore` in one database. Run it twice |
| `chat.py` | chat yourself: `/user`, `/thread`, `/memories`, and `--postgres` |
| `memory_tools.py` | `Context`, the `remember` tool, the `all_memories` and `relevant_memories` middlewares |
| `embeddings.py` | the local embedding model for semantic search |

### `3_semantic_search.py` — only what matters goes into the prompt

`all_memories` puts every fact into every prompt. With 4 facts that is fine.
With 500 facts it is slow and expensive. Give the store an embedding index and
`search(query=...)` returns the facts closest in **meaning**:

```python
store = InMemoryStore(index={"embed": embed, "dims": 384, "fields": ["fact"]})
store.search(("memories", "jana"), query="Who looks after my dog?", limit=3)
```

`embed` is a plain function `list[str] -> list[vector]`. Here it runs
`sentence-transformers/all-MiniLM-L6-v2` in this Python process, the same
library as the Qdrant lessons in `03_DB`. The `relevant_memories` middleware
uses the newest user message as the query.

### `4_postgres.py` — the production setup

```python
with (
    PostgresSaver.from_conn_string(POSTGRES_URL) as checkpointer,
    PostgresStore.from_conn_string(POSTGRES_URL, index=INDEX) as store,
):
    checkpointer.setup()   # tables for threads
    store.setup()          # tables for facts + the pgvector extension
```

Run 1 (thread `jana-monday`) saves the facts. Run 2 is a new process and a new
thread (`jana-friday`), and it still knows Jana. The script then shows the rows:
table `store` holds the facts (the namespace becomes the text `memories.jana`),
`store_vectors` holds one vector per fact, `checkpoints` holds the threads.
`uv run 4_postgres.py --forget` deletes Jana's facts and threads.

## Run

Same local model as lessons 01–30: `unsloth/gemma-4-E4B-it-qat-GGUF` in
Unsloth Studio on `http://localhost:8888/v1`, with `UNSLOTH_API_KEY` in `.env`
(see `.env.example`) or in your shell.

`4_postgres.py` and `chat.py --postgres` use the Postgres of lesson 15 (host
port 5436, image `pgvector/pgvector:pg18`).

```bash
uv sync      # torch comes with sentence-transformers: the .venv is about 1 GB
docker --context podman compose -f ../15_agent_short_term_memory/docker-compose.yml up -d

uv run 1_store_basics.py
uv run 2_agent_remembers.py
uv run 3_semantic_search.py      # the first run downloads the model, 87 MB
uv run 4_postgres.py && uv run 4_postgres.py
uv run chat.py --postgres
```

Good test for `chat.py`: tell it two facts about you, type `/thread work`
(an empty chat) and ask about them. It knows. Type `/memories` to see the
store, then `/user petr` and ask again. Petr gets nothing.

## What to remember

- **Two ids, two jobs.** `thread_id` picks the conversation, `user_id` (in
  `context=`) picks the facts. A `thread_id` is global, so `chat.py` builds it
  from both: `"jana-work"`. Otherwise Jana's "work" and Petr's "work" are one chat.
- **Write: in the hot path or in the background.** Here the model calls
  `remember` during the chat. It is simple, but it costs a tool call, and a
  small model can miss a fact or save it twice. The other way is a background
  job after the chat that reads the thread and extracts the facts.
- **Read: all facts or relevant facts.** `all_memories` is safe until the
  list gets long. `relevant_memories` keeps the prompt small, but it can miss
  a fact (see "What we saw").
- **Facts that must never be missed go into every prompt.** An allergy, the
  user's language, a hard rule. Keep them in one "profile" document per user
  (one fixed key, overwritten by every `put`) and always load it. Use search
  only for the long tail.
- **Three kinds of long-term memory** in the LangChain docs:

  | Kind | Example | In the store |
  |---|---|---|
  | Semantic | "Jana is vegetarian" | facts, like in this lesson |
  | Episodic | "last time this fix worked" | past runs, used as examples |
  | Procedural | "answer Jana in Czech" | instructions the agent rewrites for itself |

- **The stores:** `InMemoryStore` (RAM), `SqliteStore` (package
  `langgraph-checkpoint-sqlite`, search through `sqlite-vec`), `PostgresStore`
  (package `langgraph-checkpoint-postgres`, search through pgvector). Same API.
  The SQLite and Postgres stores also support a TTL, so facts can expire. This
  lesson does not use it.
- **Deep agents use the same store.** `3_deepagents/5_backends` puts it behind
  a file system (`StoreBackend`).

## What we saw

Measured on 2026-10-23 with Gemma 4 E4B on this Mac.

**The first prompt saved every fact 2 or 3 times.** For 4 facts the model made
9 `remember` calls. After the first round, the facts were already in the
system prompt, but the user message still said "I live in Brno …", so it saved
them again. Two prompt lines fixed it: "call the remember tool once for every
**new** fact" and "Never save a fact that is already in the list." After that,
6 of 6 runs made exactly 4 calls.

**"Never guess" was too strong.** With the facts in the prompt, the agent still
said "I don't know your preferences" to "Suggest a dinner", and "I do not know
what specific Portuguese phrases you should practice". The prompt now says "If you do not know a
fact about the user, say so. Never invent one." After that, every run used the
facts: "Since you are vegetarian, …". Petr still gets "I do not know".

**Semantic search finds what SOUNDS close, not what MATTERS.** The 10 facts
ranked like this (cosine similarity, `all-MiniLM-L6-v2`):

| Question | Top 3 | Missed |
|---|---|---|
| Who looks after my dog while I am away? | dog Rex 0.35, Tomas looks after Rex 0.20, Lisbon 0.12 | — |
| Which phrases should I practise before my trip? | Portuguese 0.22, Lisbon 0.20, Tomas 0.16 | — |
| What should I cook tonight? | vegetarian 0.22, nurse 0.12, volleyball 0.12 | allergic to peanuts, rank 7 of 10 (0.03) |

The wording matters too. "Who can take care of my pet next week?" put the
Tomas fact at rank 4, so with `limit=3` the agent answered "I don't have
information about who can watch your dog". "Who looks after my dog while I am
away?" put it at rank 2.

**Parallel tool calls crashed the process.** The model often calls `remember`
2 or 3 times in one turn, and the agent runs those calls in parallel threads.
Two `encode()` calls of the embedding model at the same time crashed Python
(exit 139, segfault). A test with 8 threads crashed 3 of 3 times. With a lock
in `embeddings.py` it passed 3 of 3, and `chat.py` passed 5 of 5.

| Script | Time |
|---|---|
| `1_store_basics.py` | 0.2 s |
| `2_agent_remembers.py` | 4.7 s (9.4 s with the first prompt and its 9 tool calls) |
| `3_semantic_search.py` | 7.2–8.4 s (model load included) |
| `4_postgres.py` | 4.9–7.8 s |
