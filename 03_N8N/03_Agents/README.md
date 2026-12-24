# AI in n8n: LLMs, chains and agents

Tested on **n8n 2.45.4** with OpenAI **`gpt-6-luna`** (October 2026).

| Folder | What it shows |
| ------ | ------------- |
| `1-llm-basic` | One call to a model with the OpenAI app node. No chain, no memory. |
| `2-llm-chains/1-simple-chains` | The **Basic LLM Chain** node with a chat model sub-node. |
| `2-llm-chains/2-graphs` | Chains wired into graphs: sequential, parallel, condition, loop. |
| `3-ai-agents/1-simple-agents` | The **AI Agent** node with memory. |
| `3-ai-agents/2-tools` | Agent tools: built-in (Wikipedia), your own code, SaaS apps, and **human approval** before a tool runs (3.2.8). |
| `3-ai-agents/3-vector` | RAG: the agent searches Qdrant. |
| `3-ai-agents/4-db` | Agents on the 5 shop databases (same databases as `02_Basics/03-DB`). |
| `3-ai-agents/5-mcp` | MCP: n8n as an MCP server and as an MCP client. |
| `3-ai-agents/6-multi-agent` | One agent calls two specialist agents as tools (**AI Agent Tool** node). |
| `4-subworkflows` | An agent calls other workflows as tools. |
| `5-custom-agents` | Your own LangChain (`createAgent`) or LangGraph (`StateGraph`) code in a **Code** node. |

## Prerequisites

1. Start n8n (`../docker-compose.yml`) and the databases (`../databases`).
2. Create the credentials. The template has an `OpenAI account` entry: put your
   key there, then run the `credentials` command from
   [`00_N8N-API`](../00_N8N-API/README.md#creating-credentials-from-a-config-file).
3. Import a folder. The import links every node to the credential with the same
   name, and links sub-workflow tools to the new workflow IDs:

   ```bash
   cd Version_3/04_N8N/00_N8N-API
   uv run workflow_manager.py import ../03_Agents/3-ai-agents/4-db
   ```

Some tools need their own keys (SerpAPI, Wolfram Alpha, NASA, OpenWeatherMap,
Gmail, Google Sheets, Slack). Those workflows import fine, but run only after you
add the credential.

## The model

Every workflow uses the **OpenAI Chat Model** node with `gpt-6-luna`
($0.10 / $0.50 per 1M input / output tokens). Two settings matter:

- Keep **Use Responses API** on (the default). On `/v1/chat/completions`,
  `gpt-6-luna` refuses tools: *"Function tools with reasoning_effort are not
  supported for gpt-6-luna in /v1/chat/completions"*.
- Do not set **Temperature**. `gpt-6-luna` is a reasoning model and rejects it.

To try another provider, swap only the model sub-node. The chain or agent stays
the same. See `2-llm-chains/1-simple-chains/README.md`.

## What LangChain is inside n8n

The AI nodes are built on **LangChain JS**. n8n 2.45.4 ships `langchain`
1.2.30, `@langchain/core` 1.2.8 and `@langchain/classic` 1.0.27 (read from the
container: `node_modules/@n8n/n8n-nodes-langchain/package.json`).

| n8n node | LangChain object inside |
| -------- | ----------------------- |
| Basic LLM Chain (v1.9) | An LCEL pipe: `ChatPromptTemplate.fromMessages(...).pipe(model).pipe(outputParser)`. Not the old `LLMChain` class. |
| AI Agent (v3.x) | `createToolCallingAgent` from `@langchain/classic/agents`, one model step at a time. The loop is **n8n's**, not LangChain's: every tool call goes back to the n8n engine, the tool runs as a real n8n node, then the agent node runs again. That is why each tool shows up as its own node in the execution. |
| AI Agent (v2.x) | `createToolCallingAgent` + `AgentExecutor` (the classic LangChain loop). |
| AI Agent (v1.x) | The old agent types: Conversational, OpenAI Functions, Plan and Execute, ReAct, SQL, Tools. Deprecated since n8n 1.82.0, removed in n8n 3.0. |
| OpenAI Chat Model | `ChatOpenAI` from `@langchain/openai`. |
| **n8n Agents** (Preview, the **Agents** item in the sidebar) | **Not LangChain.** `@n8n/agents` on the Vercel AI SDK (`ai` 7.x). Not covered in this course. |

`@langchain/classic` is where LangChain 1.0 moved its old APIs (`AgentExecutor`,
`createToolCallingAgent`, `LLMChain`). So the AI Agent node runs on LangChain's
legacy agent API. The new LangChain 1.x `createAgent` is in the container, but
no n8n node uses it. You can use it yourself in a Code node: see
`5-custom-agents`.

LangGraph is in the container too, but only n8n's own AI Workflow Builder uses it.
You can build your own `StateGraph` in a Code node: see `5-custom-agents/5.2`.

## Deprecated

| What | Status | Use instead |
| ---- | ------ | ----------- |
| AI Agent "Agent type" setting (v1) | Deprecated since 1.82.0, removed in 3.0 | AI Agent v3 (always a tools agent) |
| LangChain Code node | Deprecated and hidden since 2.35.0. The API refuses to import it. | A normal Code node with LangChain (`5-custom-agents`) |
| MCP over SSE | Old MCP transport | Streamable HTTP (`5-mcp`) |

Docs: [AI Agent node](https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.agent/),
[LangChain Code node](https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.code/),
[LangChain in n8n](https://docs.n8n.io/build/integrate-ai/langchain-in-n8n/),
[n8n Agents](https://docs.n8n.io/build/build-and-manage-agents/),
[Human-in-the-loop for tools](https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools/).
