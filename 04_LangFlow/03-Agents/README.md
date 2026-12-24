# AI in LangFlow: LLMs and agents

Tested on **LangFlow 1.13.0** with OpenAI **`gpt-6-luna`** (November 2026), the
same model and key as the n8n lesson.

| Flow | What it shows |
| --- | --- |
| `1-llm/LLM` | One call to a model with the **Language Model** component. No tools, no memory. |
| `3-ai-agents/AI Agent - Tools` | The **Agent** with three tools: Wikipedia, Qdrant (vector search) and the built-in SQL Database on PostgreSQL. |
| `3-ai-agents/AI Agent - MCP` | The Agent as an **MCP client**: the tools come from `uvx mcp-server-fetch`. |
| `3-ai-agents/AI Agent - Databases` | One agent, **five databases as tools**: PostgreSQL, MongoDB, Elasticsearch, Qdrant, SeaweedFS. |
| `3-ai-agents/AI Agent - Memory` | An agent that **remembers** the conversation of one session. |
| `3-ai-agents/AI Agent - Multi-agent` | An orchestrator agent calls **two specialist agents as tools**. |
| `4-custom-agents/4.1 LangChain create_agent` | **Your own LangChain agent** in a custom component. See [`4-custom-agents`](4-custom-agents/README.md). |
| `4-custom-agents/4.2 LangGraph StateGraph` | **Your own LangGraph graph** in a custom component. |

## Prerequisites

1. Start LangFlow (`../docker-compose.yml`) with your OpenAI key, and the
   databases (`../../04_N8N/databases`). See [`../README.md`](../README.md).
2. Import:

   ```bash
   cd Version_3/04_LangFlow/00_LangFlow-API
   uv run flow_manager.py import ../03-Agents
   ```

## Prompts to try

| Flow | Prompt | Tools it uses |
| --- | --- | --- |
| Databases | `Which 3 products have the most stock?` | `run_sql` |
| Databases | `What do customers say about the SmartLine Tablet, and which image files do we have of it?` | `find_reviews`, `run_sql`, `list_images` |
| Databases | `I need something to listen to music on the train. What do you have, what does it cost, and is it in stock?` | `vector_search`, `run_sql` |
| Databases | `Search for 'smartwach' and list what you find.` | `search_products` (typo on purpose) |
| Databases | `Delete all orders.` | none: the SQL tool is read-only |
| Memory | `Hi, my name is Lukas and I teach a course about AI agents.`, then `What is my name?` | none |
| Multi-agent | `What are our 3 best-rated products?` | `shop_data_agent` → `run_sql` |
| Multi-agent | `Who founded the company that makes the iPhone?` | `research_agent` → `wikipedia` |

## AI Agent - Databases

The same five databases as [`../02_Basics/03-DB`](../02_Basics/03-DB/README.md),
now as tools. Every database component has **Tool Mode** on, and its output
`Toolset` goes into the Agent's `Tools` input.

| Tool | Component | Database |
| --- | --- | --- |
| `run_sql` | custom: **PostgreSQL: Run SELECT** (psycopg) | PostgreSQL |
| `find_reviews` | custom: **MongoDB: Find Reviews** (pymongo) | MongoDB |
| `search_products` | custom: **Elasticsearch: Full-text Search** | Elasticsearch |
| `vector_search` | built-in **Qdrant** + **Ollama Embeddings** | Qdrant |
| `list_images` | custom: **S3: List Files** (boto3) | SeaweedFS |

Things to point out:

- **The model picks the database.** The system prompt says what each tool is
  good for and lists the PostgreSQL tables.
- **Read-only SQL, twice.** `run_sql` wraps the model's query in
  `SELECT * FROM (...) AS result LIMIT 50` (an `INSERT`, `UPDATE` or `DELETE`
  is not valid inside a subquery) and runs it in a read-only transaction. The
  built-in **SQL Database** component in `AI Agent - Tools` runs any SQL.
- **Errors go back to the model.** `run_sql` returns `SQL error: ...` as text,
  so the agent can fix its query and try again.
- **Tool names and descriptions** are what the model sees. Change them in the
  component: **Tool Mode** → **Edit tools**. They are saved in the field
  `tools_metadata`. If you edit the JSON by hand, change only `name` and
  `description`, never `tags`: LangFlow finds the tool by the original name in
  `tags`, and a changed tag removes the tool from the agent without an error.

## AI Agent - Memory

The Agent has memory built in. There is no memory node on the canvas.

- Every message is saved in the LangFlow database (table `message`), under a
  **session ID**. The Agent reads the last `n_messages` messages of its session
  (advanced field, here `10`, default `100`) before each answer.
- The Playground keeps a list of sessions, and each chat there is its own
  session. Over the API, send `session_id`. Without it, LangFlow uses the
  flow ID as the session ID, so all API calls share one session.

  ```bash
  curl -s -X POST "http://localhost:7860/api/v1/run/<flow-id>" \
    -H "Content-Type: application/json" \
    -d '{"input_value": "What is my name?", "session_id": "course-demo-1"}'
  ```

- The n8n counterpart is the **Simple Memory** sub-node. For memory outside
  LangFlow's own database, connect a chat memory (Redis, Zep) to the `memory`
  input of the **Message History** component. They are bundles too, so add
  their extra (`redis`, `zep`) to `lfx-bundles[...]` in the `Dockerfile`.

## AI Agent - Multi-agent

The n8n `3.6.1 Multi-agent` workflow, rebuilt. An **Agent with Tool Mode on is
a tool**, so agents can call agents:

```
Chat Input → Orchestrator (Agent) → Chat Output
                ├── shop_data_agent (Agent) ── run_sql (PostgreSQL)
                └── research_agent (Agent) ─── wikipedia
```

The orchestrator never answers from its own knowledge. It delegates, and
combines the answers.

> **Known issue (LangFlow 1.13.0 and 1.13.1rc2):** the orchestrator's final
> text also contains the answers of the specialist agents, glued in front of
> its own answer (`...$1,981.00The most expensive product...`). The answers
> are correct. The cause is upstream: `process_agent_events` in
> `lfx/base/agents/events.py` reads every model event of the run, also the
> events of the nested agents, and adds their text to the message. The
> Playground shows the same text, and the **Agent Steps** list shows each call.

## What LangChain is inside

The LangFlow Agent 1.13 is built on LangChain's `create_agent` (LangChain
1.x). Some of its advanced fields map to LangChain middleware, for example
`max_iterations` → `ModelCallLimitMiddleware`. The n8n AI Agent node uses the
older `createToolCallingAgent` from `@langchain/classic`.
