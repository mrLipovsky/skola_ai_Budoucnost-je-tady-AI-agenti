# Prerequisites

The databases are running (`04_N8N/databases`), and the `MongoDB account`
credential exists. See [`../README.md`](../README.md).

The credential points to the database `ecommerce`. MongoDB creates the
`n8n_products` collection on the first insert, so there is nothing to create by
hand.

# Steps

1. Run the workflow `3_2_1_Mongo_Insert`

   Inserts 10 demo products into the collection `n8n_products`.

2. Run the workflow `3_2_2_Mongo_Select`

   Reads the shop's product reviews from the collection `product_reviews`.

# Clean up

```bash
docker exec n8n-db-mongodb mongosh -u admin -p admin123 --authenticationDatabase admin ecommerce --eval "db.n8n_products.drop()"
```
