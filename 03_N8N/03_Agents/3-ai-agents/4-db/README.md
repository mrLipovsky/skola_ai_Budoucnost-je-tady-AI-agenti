# Database agents

The same 5 shop databases as [`02_Basics/03-DB`](../../../02_Basics/03-DB/README.md),
now used by an AI Agent through **tool** nodes. The agent decides which tool to
call and writes the query itself.

| Workflow | Database | Tools (reads shop data) | Tool that writes |
| -------- | -------- | ----------------------- | ---------------- |
| `3.4.1 Postgres` | PostgreSQL | **Run SQL query**: the model writes one `SELECT` | **Add product** → table `n8n_products` |
| `3.4.2 MongoDB` | MongoDB | **Find reviews** (filter) and **Review statistics** (aggregation) on `product_reviews` | - |
| `3.4.3 Elasticsearch` | Elasticsearch | **Search products**: full-text search in index `products` | **Add product** → index `n8n_products` |
| `3.4.4 SeaweedFS` | SeaweedFS (S3) + PostgreSQL | **Find product** (name → id), **List product images** in bucket `product-images` | - |
| `../3-vector/3.3.1 Qdrant` | Qdrant | Vector search in `product_embeddings` | - |

Like in 02_Basics, the agents write only to the `n8n_*` sandboxes, so the shop
data stays clean. Each workflow has a sticky note with prompts to try.

## Prerequisites

The databases and credentials from `02_Basics/03-DB` (same names), plus the
`OpenAI account` credential. Import:

```bash
cd Version_3/04_N8N/00_N8N-API
uv run workflow_manager.py import ../03_Agents/3-ai-agents/4-db
```

`3.3.1 Qdrant` also needs Ollama with `all-minilm:l6-v2` running on the host.
The vectors in Qdrant were made with that model.

## Things to point out

- **The model writes the query.** SQL, MongoDB filters, aggregation pipelines
  and search words all come from `$fromAI(...)` in the tool parameters.
- **Read-only by design.** "Run SQL query" wraps the model's SQL in
  `SELECT * FROM (...) LIMIT 50`. An `INSERT`, `UPDATE` or `DELETE` is not valid
  inside a subquery, so the agent can only read.
- **Writes go through a separate, narrow tool.** "Add product" takes only a
  title, a description and a price, and writes to the sandbox.
- **MongoDB has no write tool.** Its insert operation copies fields from the
  incoming item. That fits a workflow (02_Basics) better than an agent tool.
- **The prompt lists the schema.** The Postgres prompt lists the tables and
  tells the agent to check `information_schema.columns` when unsure.
