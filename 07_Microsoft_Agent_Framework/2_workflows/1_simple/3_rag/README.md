# RAG with Qdrant

Demonstrates Retrieval Augmented Generation (RAG) using Qdrant vector database.
Everything runs locally:

- **Vector DB:** Qdrant **in memory** (`QdrantClient(":memory:")`), inside the
  script. No Qdrant server needed. The collection is rebuilt on every run.
- **Embeddings:** `text-embedding-nomic-embed-text-v1.5` served by **LM Studio**.
- **Agent model:** `unsloth/gemma-4-26B-A4B-it-qat-GGUF` served by **Unsloth
  Studio** (see `0_model/unsloth`).

Why embeddings from LM Studio and not from Unsloth? Unsloth holds **one** model
at a time, for chat and embeddings together. Every search would unload the 26B,
load the embedder, and then load the 26B back for the answer.

## Prerequisites

1. Unsloth Studio running on `http://localhost:8888` with the 26B loaded, and
   `UNSLOTH_API_KEY` in the lesson's `.env`.
2. LM Studio with `text-embedding-nomic-embed-text-v1.5` downloaded, and its
   server started (`lms server start`). It listens on `http://localhost:1234`
   and loads the embedder on the first request.

## Run

```bash
uv run main.py
```
