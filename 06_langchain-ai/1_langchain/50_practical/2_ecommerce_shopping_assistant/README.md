# 2 · E-commerce — shopping assistant on the shop's MCP server

A shopper chats with **Peak & Trail**, an online outdoor shop:

1. "I need trail running shoes for a muddy autumn race. I wear US 9.5 and my budget is 150 EUR."
2. "Do the cheaper ones come in blue?"
3. "Great, put them in my cart - blue, in my size."
4. "And if they don't fit, can I send them back?"
5. "OK, show me my cart please."

Messages 2 and 3 only make sense with **memory**: "the cheaper ones" and "my
size" were said earlier.

Real world: in 2026 shop platforms expose the catalog, the policies and the
checkout as MCP servers, so any AI agent can sell their products (Shopify
[Storefront Catalog MCP](https://shopify.dev/docs/agents/catalog/storefront-catalog),
[Global Catalog MCP](https://shopify.dev/docs/agents/catalog/global-catalog),
[Cart MCP](https://shopify.dev/docs/agents/carts-and-checkout/cart-mcp) and
[Checkout MCP](https://shopify.dev/docs/agents/carts-and-checkout/checkout-mcp);
the [Universal Commerce Protocol](https://www.shopify.com/news/ai-commerce-at-scale),
co-developed with Google). **The shop owns the server. The agent only connects.**

## Building blocks

- MCP tools through `langchain.mcp` — `async with MCPAdapter(...)` — lesson 12
- one own `@tool` next to the MCP tools — lesson 11
- memory: a checkpointer + `thread_id` — lesson 15

## How it runs: a web server that stays up

A chat **does not end**: it waits for the next message. So the backend is a
Kubernetes **Deployment** with a **Service** in front — a web server that
never exits. The agent runs **inside** it, one function call per message.

```text
 browser ──► frontend (nginx) ──► backend ×2 ──► store (the shop's MCP server)
                                     │                 └ catalog, policies, carts
                                     └──► Postgres: the chat of every shopper
```

Nothing stays in a backend pod: the chat is in Postgres (the checkpointer),
the cart is in the shop's server. So there are **2 replicas**, and any of
them can answer any shopper. The UI shows which pod answered each message.

- **The shopper id comes from code, never from the model.** The backend sends
  it in a header (`X-Shopper-Id`). The shop's server reads it and picks the
  cart. The same id is the `thread_id` of the chat.
- **One MCP session per message**: `add_to_cart` and `view_cart` in one turn
  see the same cart.

## Is a web server the right place for the agent?

Here, yes: one turn takes seconds, and a person waits for it. The rule of the
practical examples:

| The run | Where it belongs | Examples |
|---|---|---|
| seconds, a person waits for the answer | inside the web server, as here | shop, airline, insurance, telecom |
| minutes, or it must not be lost | a queue with workers, or one Job per run | logistics · automotive, HR, legal, energy |
| at a fixed time | a CronJob | banking |

A longer run does not belong here. Kubernetes stops a pod when it needs to: a
rollout, a scale down, a node drain, a node that dies, a pod out of memory. It
sends `SIGTERM`, waits 30 s by default, then kills the pod
([pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)).
uvicorn takes no new requests and lets the open turns finish
([graceful shutdown](https://uvicorn.dev/deployment/#graceful-shutdown)), but
only for those 30 s. A longer turn is cut off. The checkpointer keeps every
finished step, so the chat is not lost, but this code does not finish the
broken turn.

Measured on 2026-10-25, with the grace time set to 60 s for the test: a
backend pod deleted in the middle of a turn logged `Waiting for connections
to close`, and the agent went on. But the model was busy that day (33 s per
step, 250 s for message 1), so the turn was cut off when the 60 s were over.

A production web server with agents inside adds these (not built here):

- `terminationGracePeriodSeconds` longer than the longest turn, and a short
  `preStop` sleep, so the Service stops sending requests before the stop
- a limit of turns per pod (more get `503` at once), and the number of open
  turns as a metric: it shows how full a pod is, and the pods can scale on it
- a [PodDisruptionBudget](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/),
  so a node drain never stops all pods at the same time
- resume a broken turn from its last saved step on the next request
  (`astream(None, config)`, see [durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution))
- tools that are safe to run twice (an idempotency key): a resumed turn runs
  the tool that was cut off again

Memory: the model runs behind the gateway, not in the pod. A turn holds only
its messages and an open HTTP call, so the pod mostly waits. The limit is
usually the model: more pods do not help when the model is busy.

## Folders

| Folder | What | Image |
|---|---|---|
| `backend/` | `agent.py` (the agent), `main.py` (the terminal chat), `server.py` (FastAPI), `checkpointer.py`, `tools.py` | `shop-backend` |
| `store_mcp_server/` | the shop's MCP server (FastMCP 4.1, its own `uv` project): stdio for the terminal, `--http` for the web | `shop-store-mcp` |
| `frontend/` | React + TypeScript (Vite): the chat and the cart | `shop-frontend` (nginx) |
| `k8s/` | namespace `shop`, `secrets.yaml` (local default keys), Postgres, the store, the backend (2 replicas), the frontend | |

`checkpointer.py` picks the checkpoint store from `CHECKPOINT_URL`: a SQLite
file on the laptop, Postgres in the cluster. A SQLite file on a Kubernetes
volume is not enough: a normal volume attaches to one node only, so a second
pod cannot use it.

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The agent asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).
The shop runs offline.

**1 · The terminal chat** — it starts the shop's server itself, over stdio.

```bash
cd backend && uv sync
uv run main.py --demo     # the 5 messages above
uv run main.py            # chat yourself, empty line to stop
```

**2 · The web app on the laptop** — three terminals.

```bash
cd store_mcp_server && uv run server.py --http     # http://localhost:8020/mcp
cd backend && uv run server.py                     # http://localhost:8002
cd frontend && npm install && npm run dev          # http://localhost:5172
```

**3 · In Kubernetes** (the k3d cluster from [`../0_local_kubernetes`](../0_local_kubernetes/); on Podman, `podman` for `docker`):

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/shop-backend:1.0 backend
docker build --load -t localhost/shop-store-mcp:1.0 store_mcp_server
docker build --load -t localhost/shop-frontend:1.0 frontend
k3d image import localhost/shop-backend:1.0 localhost/shop-store-mcp:1.0 \
  localhost/shop-frontend:1.0 -c langchain-agents

kubectl apply -k k8s/
kubectl -n shop port-forward svc/frontend 8082:80                     # http://localhost:8082
```

## What we saw

Measured on 2026-10-23 (kind on Podman, Gemma 4 E4B). The **k3d** row is from
2026-10-24, in the cluster of [`0_local_kubernetes`](../0_local_kubernetes/):

| Test | Result |
|---|---|
| `uv run main.py --demo` (5 messages) | 18 s |
| the same 5 messages through the UI's API, in the cluster | 15 s, answered by **both** pods, memory intact |
| **k3d**: the same 5 messages | 15 s · all 5 went to one pod this time · the blue shoes in the cart |
| two shoppers at the same time (`uv run server.py` on the laptop) | two carts: the blue shoes in one, the socks in the other |
| images | backend 549 MB · store 356 MB · frontend 55.7 MB |

- Message 2 was answered **from memory**, with no tool call: the search result
  from message 1 already listed the colors in stock.
- Once the small model wrote its own thinking as the reply ("The user wants
  to add…"). One prompt line fixed it: "Talk to the shopper directly, in 1-3
  short sentences."
- The first version of the shop's server had **one cart per process**. That was
  fine in the terminal and wrong on the web: every shopper saw the same cart.

## Clean up

```bash
kubectl delete namespace shop
```
