# Databases in LangFlow

These flows read the five shop databases of the n8n lesson
([`04_N8N/databases`](../../../04_N8N/databases/README.md)). The same data, the
same ports, the same passwords — so you can compare one tool with the other.

| Flow | Database | Component | Try with |
| --- | --- | --- | --- |
| `3.1 Postgres - SQL query` | PostgreSQL | built-in **SQL Database** | `SELECT name, brand, price, stock_quantity FROM products ORDER BY price DESC LIMIT 5` |
| `3.2 MongoDB - Find reviews` | MongoDB | **custom** (pymongo) | `tablet` |
| `3.3 Elasticsearch - Full-text search` | Elasticsearch | **custom** (elasticsearch) | `wireles headphones` (the typo is on purpose: fuzzy search) |
| `3.4 Qdrant - Vector search` | Qdrant | built-in **Qdrant** + **Ollama Embeddings** | `something to listen to music on the train` |
| `3.5 SeaweedFS - List files` | SeaweedFS (S3) | **custom** (boto3) | `images/products/1/` |

Every flow is `Chat Input → database component → Chat Output`. Type the
query, the search words or the folder in the Playground.

## Prerequisites

1. Start the databases (they load the shop data on the first start):

   ```bash
   cd Version_3/04_N8N/databases
   docker compose up -d
   ```

2. For `3.4 Qdrant`: Ollama on the host with `all-minilm:l6-v2`. The vectors in
   Qdrant were made with that model, so the query must use it too.

3. Import this folder:

   ```bash
   cd Version_3/04_LangFlow/00_LangFlow-API
   uv run flow_manager.py import ../02_Basics/03-DB
   ```

## How LangFlow reaches the databases

LangFlow runs in its own container. Inside it, `localhost` means the LangFlow
container. So every flow uses **`host.docker.internal`** and the **host port**
of the database (Postgres `5433`, Qdrant `6335`, MongoDB `27017`,
Elasticsearch `9200`, SeaweedFS S3 `8333`). `LANGFLOW_SSRF_ALLOWED_HOSTS` in
`../../docker-compose.yml` must allow that host name.

The connection strings sit in the component fields. They are the local course
passwords from `04_N8N/databases`, so that is fine here. On a real server, put
them in **Settings → Global Variables** and reference them.

## Things to point out

- **Built-in vs. custom.** LangFlow has built-in components for SQL and for
  vector stores. For a plain MongoDB query, an Elasticsearch full-text search
  or an S3 listing there is no built-in component (the MongoDB and
  Elasticsearch components are vector stores, and `S3 Bucket Uploader` only
  uploads). A custom component is 30 lines of Python, and you can read and
  change it in the canvas (**Code** button). This is the big difference from n8n.
- **Since 1.13 most integrations are bundles.** Qdrant, MongoDB,
  Elasticsearch, PGVector and Wikipedia live in the `lfx-bundles` package. The
  course `Dockerfile` installs them. `pymongo` and `boto3` are already in the
  stock image, and `elasticsearch` comes with the `elastic` bundle, so the
  custom components can import all three.
- **Custom components can be tools.** The text input has `tool_mode=True`. Switch
  **Tool Mode** on in the component, connect it to an Agent's `Tools`, and the
  agent can query the database (see `03-Agents/3-ai-agents/AI Agent - Databases`).
- **Two rules LangFlow 1.13 checks in custom code:**
  - An input must not have the name of a component method. `index` is one, so
    the Elasticsearch input is `index_name`. The error is *"has input(s)
    'index' named after a method of the component"*.
  - The default value of a `SecretStrInput` does not reach the code: the field
    starts empty, and pymongo silently connects to `localhost`. Use
    `SecretStrInput` for real secrets (and a global variable), `StrInput` for a
    visible default.
