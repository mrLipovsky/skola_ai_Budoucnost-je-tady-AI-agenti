# 5 · Memory — a personal assistant that remembers

Jana chats with **Pal**, a personal assistant. She has many chats, and Pal
remembers on two levels:

| Chat | Jana writes | Pal can answer because of |
|---|---|---|
| 1 | "Hi! I live in Brno and I have a dog called Rex." | — |
| 1 | "He is a beagle. And I drive a Skoda Octavia." | **short-term** memory: "he" is Rex, said one message ago |
| 2 (new) | "What is the name of my dog?" | **long-term** memory: chat 2 starts empty, but the fact "has a dog called Rex" is in the store |
| 2 | "I sold the Octavia. I have a new car now, a Subaru Impreza!" | the memory manager **updates** a fact |
| 3 (new) | "Which car do I drive?" | long-term memory, with the new value |

Petr asks "What is the name of my dog?" and gets "I do not know". His facts
are in another namespace.

Real world: ChatGPT keeps "saved memories" next to the chat history, and the
user can see and delete them in **Settings > Personalization > Manage
memories**. Deleting a memory does not delete the chat it came from, and
deleting a chat does not delete the memory
([Memory FAQ](https://help.openai.com/en/articles/8590148-memory-faq)).
This example has the same two parts, and the UI has the same page.

## Building blocks

- runtime context: who is talking comes from code, not from the model — lesson 14
- short-term memory: a checkpointer + one `thread_id` per chat — lesson 15
- long-term memory: a store + one namespace per user — lesson 16
- structured output: the memory manager returns a schema — lesson 13

## The two memories

| | Short-term | Long-term |
|---|---|---|
| What | every message of **one chat** | **facts** about one user |
| Where in LangGraph | the checkpointer, `checkpointer=` | the store, `store=` |
| Address | `thread_id` = `"jana/07f6b59c"` (user + chat) | namespace `("memories", "jana")` + a key |
| Who writes it | the agent, by itself, after every step | the **memory manager** — see below |
| Who reads it | the agent, by itself: it IS the agent's state | the `remembered_facts` middleware, before every model call |
| A new chat | starts empty | sees every fact |
| Postgres tables | `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` | `store` |
| In the UI | the chats on the left | the **Memory** page |

One database holds both. On the laptop it is a SQLite file
(`backend/memory.sqlite`), in the cluster Postgres. `database.py` picks one
from `DATABASE_URL`.

The store also keeps the app's own lists, in two more namespaces: `("users",)`
(the dropdown) and `("chats", user)` (the chat list on the left). Only
`("memories", user)` is long-term memory. The store is a plain key-value
database with folders — the app decides what goes in.

## One message, step by step

```text
 browser ──► POST /api/users/jana/chats/07f6b59c  {"text": "I sold the Octavia ..."}
                │
                1. agent.astream(new message, thread_id "jana/07f6b59c", context=Context("jana"))
                │    └─ remembered_facts: read ("memories","jana") → put every fact into the system prompt
                │    └─ the checkpointer adds the chat so far, the model answers, the checkpointer saves
                │  ──► {"type": "reply", ...}                       the browser shows the reply at once
                │
                2. update_memory(message, saved facts)           one more model call, structured output
                │    └─ the model proposes: update f3 → "drives a Subaru Impreza"
                │    └─ code checks the id and writes the store
                │  ──► {"type": "memory", "action": "update", ...}  the browser shows "~ updated"
                ▼
```

## Writing facts: a memory manager, not a tool

Lesson 16 gave the agent a `remember` tool: the agent decided, during the
chat, what to save. The LangChain docs call that writing memories **in the
hot path**. The other way is **in the background**: a separate step reads the
conversation and extracts the facts
([Memory overview](https://docs.langchain.com/oss/python/concepts/memory)).
This example takes the second way, and runs it right after each reply.

| | `remember` tool (lesson 16) | memory manager (here) |
|---|---|---|
| Who decides | the chat agent, between answers | a separate model call with one job |
| The agent's prompt | has to explain memory too | only about the answer |
| Can it change or delete a fact | no, only add | yes: add, update, delete |
| Cost | one tool call, only when the model wants | one model call per message, always |
| The reply waits for it | yes | no — the reply is streamed first |

The memory manager (`memory.py`) gets the saved facts with **short ids**
(`f1`, `f2`, …) and the user's newest message, and returns a `MemoryUpdate`:

```python
class Change(BaseModel):
    action: Literal["add", "update", "delete"]
    fact: str     # "has a dog called Rex" - short, third person, no name
    old_id: str   # for update and delete: "f2". For add: ""
```

**The model proposes, code decides.** The model never sees a store key. Code
maps `f2` back to the key, and skips a change with an unknown id, an empty
fact, or a fact that is already saved. An update keeps the key, so the fact
keeps its place, and the old text goes into `previous` (the Memory page shows
"was: …").

The memory manager also gets the assistant's **last message**. "Yes, he is a
beagle" means nothing without the question before it.

## Reading facts: all of them, in the prompt

`agent.py` has an async `@dynamic_prompt` middleware. Before every model call
it reads `("memories", user)` from `request.runtime.store` and adds every fact
to the system prompt. This is fine for tens of facts. For hundreds, put only
the relevant ones in: semantic search, lesson 16, `3_semantic_search.py` (and
its warning: search finds what *sounds* close, not what *matters*).

## Forgetting

| The user does | Short-term (the chat) | Long-term (the facts) |
|---|---|---|
| deletes a chat | `adelete_thread()` — gone | stay: they belong to the user ("learned in: a deleted chat") |
| deletes a fact on the Memory page | stays | gone |
| deletes the user | every thread — gone | every fact — gone |

"Forget me" must clear **both** memories. `DELETE /api/users/{user}` deletes
every thread of the user, every fact, the chat list and the user.

## How it runs: a web server that stays up

The same shape as the shop (example 2): a chat waits for the next message, so
the backend is a **Deployment** with a **Service**. The agent and the memory
manager run inside it, one request per message.

```text
 browser ──► frontend (nginx) ──► backend ×2 ──► Postgres: chats (checkpointer) + facts (store)
                                     └──► the AI gateway on the Mac (two model calls per message)
```

Nothing stays in a backend pod, so there are **2 replicas**. The chat can
start on one pod and go on on the other one; the UI shows which pod
answered.

## Folders

| Folder | What | Image |
|---|---|---|
| `backend/` | `agent.py` (the agent + the READ middleware), `memory.py` (namespaces + the memory manager), `database.py` (SQLite or Postgres), `model.py`, `main.py` (the terminal), `server.py` (FastAPI) | `memory-backend` |
| `frontend/` | React + TypeScript (Vite): users, chats, the chat, the Memory page | `memory-frontend` (nginx) |
| `k8s/` | namespace `memory`, `secrets.yaml` (local default keys), Postgres, the backend (2 replicas), the frontend | |

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The agent asks it for the alias `unsloth-gemma4-e4b`. Another gateway, key or
alias: set `LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see
`backend/.env.example`).

**1 · The terminal** — everything in RAM (`InMemorySaver` + `InMemoryStore`).

```bash
cd backend && uv sync
uv run main.py --demo     # Jana in 3 chats, then Petr
uv run main.py            # chat yourself: /new, /user petr, /memory
```

**2 · The web app on the laptop** — two terminals. The database is
`backend/memory.sqlite`; delete the file to start over.

```bash
cd backend && uv run server.py                     # http://localhost:8005
cd frontend && npm install && npm run dev          # http://localhost:5175
```

An empty database starts with two users, Jana and Petr. Click the suggestions
under the chat one by one; after message 2, click **+ New chat**. Then open
**Memory**.

**3 · In Kubernetes** (the k3d cluster from [`../0_local_kubernetes`](../0_local_kubernetes/); on Podman, `podman` for `docker`):

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/memory-backend:1.0 backend
docker build --load -t localhost/memory-frontend:1.0 frontend
k3d image import localhost/memory-backend:1.0 localhost/memory-frontend:1.0 -c langchain-agents

kubectl apply -k k8s/
kubectl -n memory port-forward svc/frontend 8084:80                   # http://localhost:8084
```

The backends restart 1–3 times on the first `apply` until Postgres is ready.

Look inside Postgres — both memories, one database:

```bash
kubectl -n memory exec postgres-0 -- psql -U assistant \
  -c "select prefix, key, value from store order by prefix" \
  -c "select thread_id, count(*) from checkpoints group by thread_id"
```

## What we saw

Measured on 2026-10-30 with Gemma 4 E4B (through the gateway) on this Mac.

| Test | Result |
|---|---|
| `uv run main.py --demo` (6 messages, 12 model calls) | 19–23 s, 5 of 5 runs end with the right 3 facts |
| one memory manager call | 1–2 s |
| the web API, 21 checks (users, chats, facts, forgetting), SQLite | all pass, 17–21 s |
| the same 21 checks in k3d (Postgres, 2 replicas) | all pass, 20 s, answered by **both** pods |
| both backend pods deleted, then read the chat and the facts | nothing lost |
| deploy into a new one-node k3d cluster | 67 s, the backend restarted 3 times until Postgres was ready |
| images | backend 432 MB · frontend 55.7 MB |

- **`method="json_schema"` mixed up the fields** on the local model: `"fact":
  "f2"`, `"old_id": "f2: has a dog called Rex"` (2 of 4 test messages).
  `method="function_calling"` (the schema as a tool the model must call)
  got all 4 right. So `memory.py` uses it.
- **A new value came back as delete + add**, and once only as the delete: the
  Octavia was gone, the Subaru was never saved (1 of 3 demo runs). The prompt
  now says "a saved fact has a new value (a new car, a new home) … Use one
  update, not a delete and an add." After that: one update in 7 of 8 test
  cases, and 5 of 5 demo runs ended with the Subaru.
- **The reply said "I've added that to my memory"** — but the reply comes
  **before** the memory manager, and the manager can skip a fact. The first
  prompt line ("Never say that you saved, noted or remembered something") still
  let "I've noted …" through in 1 of 18 replies. The line in the code now
  ("Never talk about your memory: …"): 1 of 53 replies ("I've noted you now
  drive a Subaru Impreza" — that time the fact was saved). A prompt line makes
  it rare, not impossible.
- **"I sold my car, I take the train now"** has no single right answer. In 8
  tries the manager deleted the car fact (5), deleted it and added "uses the
  train for transport" (1), or updated it to "takes the train" (1) or "no
  longer drives a car" (1).
- **`SqliteStore` and `PostgresStore` differ on an update.** SQLite runs
  `INSERT OR REPLACE`, so a `put` on an existing key gets a new `created_at`.
  Postgres runs `ON CONFLICT DO UPDATE` and keeps it. So the app keeps its own
  `learned_at` in the value and never trusts `created_at`.
- **`search()` returns 10 items by default.** Every read in this example passes
  `limit=1000`.

## What a production assistant adds (not built here)

- run the memory manager **later and less often**: when the chat goes quiet,
  in a queue, over the last few messages — not one model call per message
- a **semantic search** over the facts once there are many (lesson 16), and a
  "profile" document for facts that must never be missed (an allergy)
- **user control**: a switch to turn memory off, a temporary chat that reads
  and writes no facts, and a log of what changed
- a **TTL** on facts that expire (`SqliteStore` and `PostgresStore` support it)
- care with **sensitive facts** (health, religion): ask before saving, or never
  save them

## Clean up

```bash
kubectl delete namespace memory
```
