# Flows that build flows

The user gives a task in the chat. An agent **designs a new LangFlow flow for
that task**, LangFlow builds it, runs it once, returns the result, and
**deletes the flow**. The flow exists only for this one task. Generated flows
can read the shop databases.

```
User: "Read the SmartLine Tablet from Postgres and its reviews from MongoDB in parallel ..."
  │
  ▼
Agent (gpt-6-luna) ── writes a flow spec ──► tool "build_and_run_flow"
                                               0. check the spec          (allowlist)
                                               1. spec → flow JSON        (lfx, in-process)
                                               2. POST /api/v1/flows/      (save)
                                               3. POST /api/v1/run/{id}    (run)
                                               4. DELETE /api/v1/flows/{id} (delete)
  ◄──────────── output of the new flow ────────┘
  │
  ▼
Answer: the result, what the flow did, and the spec it ran
```

## Prompts to try

The same list is on the yellow note in the canvas. Each prompt below was run
on 2026-11-02. The agent's first spec worked every time, and every number
matched the database.

| # | Prompt | Flow the agent generated |
| --- | --- | --- |
| 1 | `Which 5 products have the lowest stock? Read them from the database and write a short restocking note for the warehouse team.` | Input + **Postgres** (fixed SELECT) → Combine → LLM → Output |
| 2 | `Read the SmartLine Tablet from Postgres and its reviews from MongoDB in parallel, then write a 3-sentence buying guide that uses both.` | **Postgres** ∥ **MongoDB** → Combine → LLM → Output |
| 3 | `Build a flow where one model turns a shop question into SQL, Postgres runs it, and a second model explains the answer in one sentence. Then run it with: Which payment method do our customers use most?` | Input → LLM (writes SQL) → **Postgres** → LLM (explains) → Output |
| 4 | `Search Elasticsearch for 'wireles headphones', then let a model write SQL that reads the exact price and stock of the found products from Postgres, and finish with a one-line answer for a customer.` | **Elasticsearch** → LLM (writes SQL) → **Postgres** → Combine → LLM → Output (7 nodes) |
| 5 | `Show the number of orders and the revenue per order status, and explain it in plain words for a manager who has 10 seconds.` | Input + **Postgres** (GROUP BY) → Combine → LLM → Output |
| 6 | `Build a small shop assistant: an agent with the Postgres tool. Ask it: Who is our best customer by total spent, and in which city do they live?` | Input → **Agent** with **Postgres** as a tool → Output |
| 7 | `Translate 'Our students build AI agents with LangFlow and n8n.' into Czech, German and Spanish, in parallel.` | Input → 3 × LLM → 3 × Output (no database) |

Good prompts for a live demo: 2 (two databases at once), 3 (the generated
flow writes its own SQL at run time) and 4 (three systems in one chain).

**See a generated flow:** switch **Keep the flow** on in the tool component.
The flow then stays in LangFlow as `[generated] <name>`, and you can open it in
the canvas.

## Prerequisites

1. The databases from [`04_N8N/databases`](../../../04_N8N/databases/README.md).
2. Import:

   ```bash
   cd Version_3/04_LangFlow/00_LangFlow-API
   uv run flow_manager.py import ../99-ideas
   ```

## The flow

`Dynamic flow builder.json`: `Chat Input → Agent → Chat Output`, with one
tool: the custom component **Build & Run a Flow** (Tool Mode).

- **The Agent** has the spec format, the component catalog and the database
  schema in its system prompt. It writes the spec and calls the tool. If the
  tool answers `SPEC ERROR` or `RUN ERROR`, the agent fixes the spec and tries
  again.
- **The tool** does the steps 0–4 above. It needs no API key: inside the
  LangFlow container, `http://localhost:7860` is LangFlow itself, and the course
  setup runs without auth. The generated model nodes use the server's
  `OPENAI_API_KEY` global variable.

## The building blocks

A generated flow may use only these types:

| Type | What it is |
| --- | --- |
| `ChatInput`, `ChatOutput`, `LanguageModelComponent`, `Agent`, `CalculatorComponent` | core LangFlow components |
| `PostgresSelect` | **trusted**: one read-only SELECT on PostgreSQL |
| `MongoReviews` | **trusted**: the reviews of a product from MongoDB |
| `ElasticSearchProducts` | **trusted**: full-text product search in Elasticsearch |
| `CombineTexts` | **trusted**: joins up to three texts, to merge parallel branches |

The four **trusted** components are custom components whose code sits in the
tool (`TRUSTED_COMPONENTS`), written by us. The tool registers them as extra
spec types for `build_flow_from_spec`. So the model can *use*
`PostgresSelect`, but it cannot change what `PostgresSelect` does. They are the
same components as in `03-Agents/3-ai-agents/AI Agent - Databases`.

`PostgresSelect` is read-only twice: it wraps the SQL in
`SELECT * FROM (...) AS result LIMIT 50` (an `INSERT`, `UPDATE` or `DELETE` is
not valid inside a subquery), and it runs it in a read-only transaction. This
matters in prompt 3: there, the SQL is written at run time by a model inside the
generated flow.

## The spec format

The same compact text format that `lfx-mcp` uses
(`../../04-MCP/2-claude-code-builds-flows`). The flow of prompt 1:

```
name: Low stock restocking note
description: Reads the 5 products with the lowest stock and writes a note for the warehouse.

nodes:
  IN: ChatInput
  PG: PostgresSelect
  C: CombineTexts
  NOTE: LanguageModelComponent
  OUT: ChatOutput

edges:
  IN.message -> C.text_1
  PG.rows -> C.text_2
  C.combined -> NOTE.input_value
  NOTE.text_output -> OUT.input_value

config:
  PG.sql_query: SELECT name, stock_quantity FROM products ORDER BY stock_quantity LIMIT 5
  NOTE.model: [{"name": "gpt-6-luna", "provider": "OpenAI"}]
  NOTE.system_message: Part 1 is the request, Part 2 the data. Write a short restocking note for the warehouse team.
```

`lfx.graph.flow_builder.build_flow_from_spec(spec, registry=...)` turns it into
the full flow JSON (a 4-node flow is about 57 KB, which is why the model writes
the spec and not the JSON). It needs no server: it reads the component registry
bundled with `lfx` (130 core components; bundle components such as Qdrant are
not in it), plus the trusted components.

## Lessons learned

- **Everything must hang off the Chat Input.** In our tests, a part of the flow
  that was not connected to the `ChatInput` never ran, and the flow returned
  nothing. A fixed query has no incoming edge, so the prompt tells the model
  to join the input and the rows with `CombineTexts`. When a flow still returns
  nothing, the tool answers `RUN ERROR: the flow returned no output`, and the
  agent can fix it.
- **One edge per input.** The model once wired two edges into one
  `input_value`. The prompt now says: join texts with `CombineTexts` first.
- **The local builder cannot wire `Prompt Template` variables** (`Input 'question'
  not found ... Available: ['tool_placeholder']`). `lfx-mcp` adds those fields in
  an extra step on the server. `CombineTexts` is the simple way around it.

## Safety: the model decides what runs

The spec comes from a model, and the user can steer the model. So the tool
checks the spec **before** it builds anything:

- Only the types in **Allowed component types** may appear (the table above).
- No node may set `code`. With `LANGFLOW_ALLOW_CUSTOM_COMPONENTS=true` a
  `CustomComponent` with `code` would run any Python on the server.

Both checks were tested: a spec with a `CustomComponent`, and a `code` field on
an allowed type, both return `SPEC ERROR` and nothing is built. Do not rely on
the prompt alone: the system prompt lists the same types, but a user can talk
a model out of a prompt.

## Ideas to take it further

- **Keep good flows.** Save a generated flow with a name when it worked, and
  reuse it next time instead of generating it again.
- **More building blocks.** Add a trusted component for Qdrant or SeaweedFS, or
  core components such as `URLComponent` + `ParserComponent` to read web pages.
  Add each new type to `allowed_types`.
- **Without the Agent.** The same steps work from a script: a model writes the
  spec, then `build_flow_from_spec` + the REST API. Or use `lfx-mcp`'s
  `create_flow_from_spec` and `run_flow` from any MCP client.
- **LangFlow's own assistant.** LangFlow 1.13 has a built-in assistant that
  builds and edits flows from natural language (`run_assistant` in lfx-mcp).
  It is a black box; this example shows every step.
