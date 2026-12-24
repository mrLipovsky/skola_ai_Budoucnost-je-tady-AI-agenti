# Prerequisites

The databases are running (`04_N8N/databases`), and the `Elasticsearch account`
credential exists. See [`../README.md`](../README.md).

Elasticsearch creates the `n8n_products` index on the first insert.

# Steps

1. Run the workflow `3_3_1_Elastic_Insert`

   Indexes 10 demo products into the index `n8n_products`.

2. Run the workflow `3_3_2_Elastic_GetData`

   Reads the shop's products from the index `products`.

# Clean up

```bash
curl -X DELETE http://localhost:9200/n8n_products
```
