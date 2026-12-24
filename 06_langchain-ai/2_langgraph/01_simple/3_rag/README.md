# 3_rag — Local RAG with Qdrant + LM Studio

A LangGraph RAG pipeline that runs **fully locally**:

- **Vector DB:** [Qdrant](https://qdrant.tech/) in **embedded/local mode** — persisted to the
  committed `qdrant_db/` folder. **No Qdrant server required.**
- **Embeddings:** `text-embedding-nomic-embed-text-v1.5` served by **LM Studio**.
- **LLM:** `google/gemma-4-e4b` served by **LM Studio**.

The knowledge base is a small **fictional** company ("Helix Robotics", `documents/`), so the answers
can only come from retrieval — not from the model's training data.

Graph: `prepareQuery → calldb (Qdrant) → formatAnswer → log`.

## Prerequisites

1. Install [LM Studio](https://lmstudio.ai/) and download:
   - `google/gemma-4-e4b` (chat)
   - `text-embedding-nomic-embed-text-v1.5` (embeddings)
2. Start the LM Studio server (Developer → Start Server, or `lms server start`). It listens on
   `http://localhost:1234`.

## Run

The `qdrant_db/` folder is already committed, so you can run the example directly:

```bash
uv run main.py
```

To rebuild the vector DB from `documents/` (only needed if you change the documents):

```bash
uv run ingest.py
```

> Note: local Qdrant takes a file lock on `qdrant_db/`, so don't run `ingest.py` and `main.py` at
> the same time.
