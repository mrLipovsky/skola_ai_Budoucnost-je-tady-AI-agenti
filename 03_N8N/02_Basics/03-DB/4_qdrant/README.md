# Prerequisites

1. The databases are running (`04_N8N/databases`), and the `QdrantApi account`
   and `Ollama account` credentials exist. See [`../README.md`](../README.md).

2. Ollama runs on your computer and has the embedding model:

   ```bash
   ollama pull all-minilm:l6-v2
   ```

   This is the same model (`all-MiniLM-L6-v2`, 384 dimensions) that made the
   stored vectors of the shop's `product_embeddings` collection. A search only
   makes sense when the question and the stored vectors come from the same
   model.

No collection to create by hand: the Qdrant node creates `n8n_products` on the
first insert, with the vector size of the embedding model.

UI - `http://localhost:6335/dashboard`

# Steps

1. Fill the collection `n8n_products` with data via workflow `3_4_1_Qdrant_InsertDocuments`

2. Search the shop's `product_embeddings` collection via `similarity search` with workflow `3_4_2_Qdrant_GetMany`

# Clean up

```bash
curl -X DELETE http://localhost:6335/collections/n8n_products
```
