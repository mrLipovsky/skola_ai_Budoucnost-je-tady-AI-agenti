# 5_subgraph — Parallel web + RAG, with a RAG subgraph

A parent LangGraph that fans out to two branches in parallel and merges them:

```
prepareQuery ─┬─> apicall (Tavily web search) ─┬─> summarize -> log
              └─> rag (RAG subgraph)           ┘
```

- **rag** is a compiled **subgraph** (`subgraph/main_subgraph.py`) added as a node. It shares the
  parent's `State` (`state.py`), so `question` flows in and `answer` flows back out automatically.
- The subgraph does **local RAG**: **Qdrant** (embedded/local mode, committed `subgraph/qdrant_db/`)
  + **LM Studio** embeddings (`text-embedding-nomic-embed-text-v1.5`) + **`google/gemma-4-e4b`**.
- **apicall** uses the **Tavily MCP** web-search server (needs `TAVILY_API_KEY`).

The knowledge base is a small **fictional** company ("Helix Robotics", `subgraph/documents/`). The
default question — *"How does the Helix K-7 drone's flight range compare to typical consumer
drones?"* — is answered by combining the **internal** spec from RAG (42 km) with **public** consumer
drone ranges from the web search.

## Prerequisites

1. [LM Studio](https://lmstudio.ai/) with `google/gemma-4-e4b` and
   `text-embedding-nomic-embed-text-v1.5` downloaded; server running on `http://localhost:1234`.
2. A `TAVILY_API_KEY` available in your environment (for the web-search branch).

## Run

The `subgraph/qdrant_db/` folder is already committed, so run the graph directly:

```bash
uv run main.py
```

To rebuild the vector DB from `subgraph/documents/` (only if you change the documents):

```bash
uv run subgraph/ingest.py
```

> Note: local Qdrant takes a file lock on `subgraph/qdrant_db/`, so don't run `ingest.py` and
> `main.py` at the same time.
