# Run

Tested on **LangFlow 1.13.0** (`langflowai/langflow:1.13.0`, November 2026).

## Docker Compose

Builds the course image (see `Dockerfile`) and starts LangFlow with every flag
the lessons need. The OpenAI key comes from your shell or from a `.env` file
next to `docker-compose.yml` (`OPENAI_API_KEY=sk-...`, git-ignored).

```bash
docker compose up -d --build
```

Open: `http://localhost:7860/`

## Docker run

The same without compose:

```bash
docker build -t langflow-course:latest .

docker run -d --name my_langflow -p 7860:7860 \
  -e OPENAI_API_KEY=sk-... \
  -e LANGFLOW_AUTO_LOGIN=true \
  -e LANGFLOW_SKIP_AUTH_AUTO_LOGIN=true \
  -e LANGFLOW_ALLOW_CUSTOM_COMPONENTS=true \
  -e LANGFLOW_SSRF_ALLOWED_HOSTS=host.docker.internal,localhost,127.0.0.1 \
  -e LANGFLOW_MCP_SERVER_ALLOWED_PACKAGES=mcp-proxy,lfx,mcp-server-fetch \
  -e LANGFLOW_CONFIG_DIR=/app/langflow \
  -e LANGFLOW_SAVE_DB_IN_CONFIG_DIR=true \
  -v my_langflow_data:/app/langflow \
  langflow-course:latest
```

## Why the custom image

Since 1.13 the stock image ships only the core components. Qdrant, Wikipedia,
PGVector, MongoDB, Elasticsearch and about 60 other integrations moved to the
separate **`lfx-bundles`** package. Without it, `AI Agent - Tools` fails with
*"The 'qdrant' components moved to the 'lfx-bundles' distribution"*. The
`Dockerfile` installs the bundles the course uses:

```dockerfile
FROM langflowai/langflow:1.13.0
RUN /app/.venv/bin/pip install --no-cache-dir \
      "lfx==1.13.0" \
      "lfx-bundles[qdrant,wikipedia,pgvector,mongodb,elastic]==1.2.4"
```

`lfx-bundles` has its own version line: **1.2.x pairs with LangFlow 1.13.x**,
1.3.x already needs 1.14. Bump both pins together.

The 1.13 image is RHEL 10 with Python 3.14 (it was Debian before), so there is
no `apt-get` in it any more.

## Why all those flags

The bare `docker run ... langflowai/langflow` **does not start**: the image
defaults to `LANGFLOW_AUTO_LOGIN=false` and the worker exits with
`ValueError: Username and password must be set`. Each flag turns off a default
that breaks the lessons:

| Variable | Why it is needed |
| --- | --- |
| `OPENAI_API_KEY` | LangFlow turns it into a **global variable** named `OPENAI_API_KEY` on startup, which every agent flow references. Without it those flows fail to build (see below). |
| `LANGFLOW_AUTO_LOGIN` + `LANGFLOW_SKIP_AUTH_AUTO_LOGIN` | Boot without a superuser and use the API without an API key. |
| `LANGFLOW_ALLOW_CUSTOM_COMPONENTS` | Defaults to `false`. Every flow in `02_Basics` is a custom Python component. |
| `LANGFLOW_SSRF_ALLOWED_HOSTS` | SSRF protection blocks `host.docker.internal`, that is Ollama and the databases running on the host. |
| `LANGFLOW_MCP_SERVER_ALLOWED_PACKAGES` | The `uvx` package allowlist is `mcp-proxy,lfx` only — `mcp-server-fetch` must be added for `AI Agent - MCP`. |
| `LANGFLOW_SAVE_DB_IN_CONFIG_DIR` + `-v my_langflow_data:/app/langflow` | The SQLite database (flows, global variables, API keys) lives **inside the image** by default (`/app/.venv/.../langflow/langflow.db`). Without this flag the volume holds only a secret key, and every container recreate loses all flows. |

# Databases

The database examples use the same five databases as the n8n lesson. Start
that stack once; it loads a small shop dataset into every database:

```bash
cd ../04_N8N/databases
docker compose up -d
```

See [`../04_N8N/databases/README.md`](../04_N8N/databases/README.md) for the
data, ports and passwords. From the LangFlow container the databases are
`host.docker.internal:<host port>` (never `localhost`, that is the container
itself):

| Database | URL inside a flow |
| --- | --- |
| PostgreSQL | `postgresql://postgres:Heslo_1234@host.docker.internal:5433/ecommerce` |
| Qdrant | `http://host.docker.internal:6335`, collection `product_embeddings` |
| MongoDB | `mongodb://admin:admin123@host.docker.internal:27017/?authSource=admin` |
| Elasticsearch | `http://host.docker.internal:9200` |
| SeaweedFS (S3) | `http://host.docker.internal:8333`, `admin` / `password123` |

The Qdrant vectors were made with `all-MiniLM-L6-v2`, so the flows embed the
query with the same model in Ollama:

```bash
ollama pull all-minilm:l6-v2
```

# Services used by the examples

| Example | Needs |
| --- | --- |
| `02_Basics/00-basics`, `01-flow` | nothing |
| `02_Basics/02-API` | internet |
| `02_Basics/03-DB` | the 5 databases (see above), Ollama (`all-minilm:l6-v2`) for Qdrant |
| `03-Agents/1-llm` | OpenAI API key (`gpt-6-luna`) |
| `03-Agents/3-ai-agents/AI Agent - MCP` | OpenAI API key, internet (`uvx mcp-server-fetch`) |
| `03-Agents/3-ai-agents/AI Agent - Tools` | OpenAI API key, Ollama (`all-minilm:l6-v2`), databases: Qdrant `:6335` + PostgreSQL `:5433` |
| `03-Agents/3-ai-agents/AI Agent - Databases` | OpenAI API key, Ollama (`all-minilm:l6-v2`), all 5 databases |
| `03-Agents/3-ai-agents/AI Agent - Memory` | OpenAI API key |
| `03-Agents/3-ai-agents/AI Agent - Multi-agent` | OpenAI API key, PostgreSQL `:5433`, internet (Wikipedia) |
| `03-Agents/4-custom-agents/*` | OpenAI API key, internet (Wikipedia) |
| `99-ideas/1-dynamic-flows` | OpenAI API key; PostgreSQL, MongoDB, Elasticsearch for the database prompts |
| `04-MCP/1-flow-as-mcp-tool` | nothing |
| `04-MCP/2-claude-code-builds-flows` | `uv` on the host (`uvx --from lfx lfx-mcp`) |

## How the OpenAI key reaches the flows

The key itself is **never** stored in the flow files. Every `Agent` / `Language Model`
node instead holds a *reference* to a LangFlow global variable:

```json
"api_key": { "value": "OPENAI_API_KEY", "load_from_db": true }
```

Use the same key as the n8n lesson: n8n reads it from its `OpenAI account`
credential, LangFlow from the environment of its container.

LangFlow creates that global variable automatically at startup from the
`OPENAI_API_KEY` environment variable (`OPENAI_API_KEY` is on LangFlow's built-in
`variables_to_get_from_environment` list, and `store_environment_variables` defaults
to `true`). So the key in `.env` (compose) or `-e OPENAI_API_KEY=sk-...` (docker run)
is all it takes — import a flow and it runs, with no key pasted into any node.

> **`Error building Component Agent: OPENAI_API_KEY variable not found`**
> means the reference is dangling: the container was started without
> the key, so the global variable was never created. Either recreate
> the container with the key (the `my_langflow_data` volume keeps your flows), or
> add it by hand in **Settings → Global Variables** as a `Credential` named exactly
> `OPENAI_API_KEY`. Check what exists with:
>
> ```bash
> curl -s http://localhost:7860/api/v1/variables/ | jq '.[].name'
> ```

## The model

Every flow uses OpenAI **`gpt-6-luna`**, the same model as the n8n lesson,
with the same OpenAI key.

- **The dropdown lists it.** When the `OPENAI_API_KEY` global variable holds a
  valid key, LangFlow 1.13 reads the live model list from OpenAI (`OpenAI` is a
  "conditional live provider"). Without a key you see only the built-in list,
  which ends at `gpt-5.4`.
- **`temperature` is ignored.** `gpt-6-luna` is a reasoning model and rejects
  it. LangFlow 1.13 drops the setting on its own and logs
  `model.remediation.applied name=temperature-unsupported`. So the
  `Language Model` component in `1-llm` runs, even with its temperature slider.
- **Tools work.** In n8n, `gpt-6-luna` needs the Responses API for tools. The
  LangFlow Agent needs no extra setting.

Since 1.13 the `Language Model` component selects the model in one `model`
field (`[{"name": "gpt-6-luna", "provider": "OpenAI"}]`), like the `Agent`
component since 1.10. The old `provider` / `model_name` fields are now only
overrides; a flow that sets them without a `model` fails with *"Model
name/provider overrides require a built-in model selection"*.

# API

Documentation: `https://docs.langflow.org/api`
Documentation: `https://docs.langflow.org/api-reference-api-examples`

Bulk import / delete / backup of the course flows from the CLI (no manual
importing in the UI): see [`00_LangFlow-API/`](./00_LangFlow-API/README.md).

```bash
cd 00_LangFlow-API
uv run flow_manager.py import ../02_Basics
uv run flow_manager.py import ../03-Agents
uv run flow_manager.py import ../04-MCP
uv run flow_manager.py import ../99-ideas
```

# MCP

LangFlow speaks MCP in three directions — each has a lesson:

| Direction | What it means | Lesson |
| --- | --- | --- |
| LangFlow as MCP **client** | A flow's Agent uses tools from an external MCP server | `03-Agents/3-ai-agents/AI Agent - MCP` |
| LangFlow as MCP **server** | Flows become tools any agent (Claude Code) can call | `04-MCP/1-flow-as-mcp-tool` |
| Agent **controls** LangFlow | Claude Code builds/runs/exports flows via `lfx-mcp` | `04-MCP/2-claude-code-builds-flows` |

The last two are wired into the repo root `.mcp.json` (`langflow`,
`langflow-builder`), so Claude Code sessions in this repo get them automatically.
Both hold values from one LangFlow database (project ID, API key): after a fresh
volume, update them as described in the two lessons.

Documentation: `https://docs.langflow.org/mcp-server`
Documentation: `https://docs.langflow.org/mcp-client`
Documentation: `https://docs.langflow.org/langflow-mcp-client`

# Advantage

Against N8N: Nodes are available as a python codes
