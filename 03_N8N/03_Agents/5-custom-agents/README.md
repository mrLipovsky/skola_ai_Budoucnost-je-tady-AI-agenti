# Your own LangChain and LangGraph code in n8n

Two workflows, both Chat Trigger → one **Code** node:

| Workflow | Code node runs | Same idea as |
| --- | --- | --- |
| `5.1 LangChain in a Code node` | LangChain 1.x: `ChatOpenAI` + four `tool()`s + `createAgent()` | LangFlow `03-Agents/4-custom-agents/4.1` |
| `5.2 LangGraph in a Code node` | your own LangGraph `StateGraph`: a `chatbot` node, a `tools` node and a conditional edge | LangFlow `03-Agents/4-custom-agents/4.2`, `06_langchain-ai/2_langgraph/05_agent/0_react_manual` |

Both have the same model and the same four tools: `get_today`, `get_weekday`,
`days_between` and `search_wikipedia`. The only difference is the loop:
`createAgent()` builds it for you, 5.2 builds it as your own graph.

Try: `What weekday was 1989-11-17, how many days ago was that, and what happened in Prague on that day?`

5.2 adds the path through the graph to the answer:

```
Graph path: START -> chatbot -> tools -> chatbot -> tools -> chatbot -> END
```

The output of the Code node also has `toolCalls` and `mermaid` (the graph as a
Mermaid diagram from `graph.getGraphAsync()` → `drawMermaid()`; paste it into
[mermaid.live](https://mermaid.live)).

In LangFlow, Wikipedia is a separate component. A Code node has no tool inputs,
so here Wikipedia is a `tool()` in the code too.

## Why not the "LangChain Code" node?

n8n deprecated the LangChain Code node in **2.35.0** and hid it from the nodes
panel. In 2.45 the API refuses to import a workflow that contains it:

```
Cannot use a "@n8n/n8n-nodes-langchain.code" node ("LangChain Code"): this node
type is deprecated. Replace the node with a supported alternative or remove it
from the workflow.
```

The docs say it "has critical security issues and isn't safe to use". In the
source, the node runs your code with `vm2` inside the main n8n process. `vm2` is
a discontinued sandbox library with known escapes. A normal Code node runs in
n8n's separate **task runner**.

(A self-hosted instance can still import it with
`N8N_DEPRECATED_NODES_BLOCK=false`. Do not do this.)

## What changes compared to the LangChain Code node

| | LangChain Code node (old) | Code node + LangChain (now) |
| - | - | - |
| Where the code runs | main n8n process (`vm2`) | task runner |
| Model | from a connected model sub-node | created in the code (`new ChatOpenAI(...)`) |
| Tools | connected tool sub-nodes | written in the code (`tool()`) |
| API key | from the n8n credential | from `$env.OPENAI_API_KEY` |
| Agent loop | your code | your code (`createAgent` or your own `StateGraph`), shown as ONE node |
| LangChain version | n8n's | n8n's (`langchain` 1.2.30, `@langchain/langgraph` 1.4.21 in n8n 2.45) |

## Setup (once)

[`../../docker-compose.yml`](../../docker-compose.yml) already has these lines:

```yaml
- NODE_FUNCTION_ALLOW_EXTERNAL=yahoo-finance2,axios,langchain,@langchain/openai,@langchain/core,@langchain/langgraph,zod
- OPENAI_API_KEY=${OPENAI_API_KEY:-}
- N8N_BLOCK_ENV_ACCESS_IN_NODE=false
- N8N_RUNNERS_INSECURE_MODE=true
```

1. Put `OPENAI_API_KEY=sk-...` in `Version_3/04_N8N/.env`, or export it in your
   shell. If both exist, **the shell wins**.
2. Recreate the n8n container: `docker compose up -d` in `Version_3/04_N8N`.

`NODE_FUNCTION_ALLOW_EXTERNAL` matches the exact text inside `require(...)`.
`@langchain/langgraph` is allowed, but `@langchain/langgraph/prebuilt` or
`@langchain/core/messages` is not. So 5.2 takes `ToolMessage` from `langchain`,
which exports it too.

`N8N_BLOCK_ENV_ACCESS_IN_NODE=false` lets every Code node and expression read
all environment variables of the container. That is fine for a local course,
never for a shared instance.

`N8N_RUNNERS_INSECURE_MODE=true` is needed for both workflows. `createAgent()`
runs on LangGraph, 5.2 is a LangGraph graph, and LangGraph changes
`Error.stackTraceLimit` on almost every step. In its default "secure" mode, the
Code node sandbox freezes `Error`, so the agent fails with:

```
Cannot assign to read only property 'stackTraceLimit' of function 'function Error() { [native code] }'
```

Insecure mode turns this freeze off for ALL Code nodes. Again: fine for a local
course, never for a shared instance.

The code also sets `useResponsesApi: true` on `ChatOpenAI`. Without it,
`gpt-6-luna` rejects the request: "Function tools with reasoning_effort are not
supported for gpt-6-luna in /v1/chat/completions".

## Traps in the Code node sandbox

- **No `fetch()`.** The task runner does not give it to the code. For an HTTP
  call (the Wikipedia tool), use n8n's helper.
- **`helpers.httpRequest`, not `this.helpers.httpRequest`.** In the task runner
  `helpers` is a global. `this.helpers` is `undefined` and fails with
  `Cannot read properties of undefined (reading 'httpRequest')`.
- **No memory.** Each chat message starts a new graph with an empty message
  list. For memory, use the AI Agent node with a memory sub-node, or add a
  LangGraph checkpointer to your own graph.

## Bigger custom agents

A small graph fits in a Code node. For a bigger custom agent (more nodes,
memory, Deep Agents, Python), write it outside n8n, for example with the
LangChain lessons of this course. Then expose it as an **MCP server** and call
it from an n8n agent with the **MCP Client** tool (`../3-ai-agents/5-mcp`). n8n
stays the place for triggers, apps and approvals. Python keeps the agent logic.
