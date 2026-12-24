# Prerequisites

The databases are running (`04_N8N/databases`), and the `Postgres account`
credential exists. See [`../README.md`](../README.md).

No table to create by hand: `3_1_1_Postgres_Insert` creates its own
`n8n_products` table (`CREATE TABLE IF NOT EXISTS`) on the first run.

# Steps

1. Run the workflow `3_1_1_Postgres_Insert`

   Inserts 10 demo products into `n8n_products`. Every run adds 10 more rows.

2. Run the workflow `3_1_2_Postgres_Select`

   Selects the 10 most expensive rows from the shop's `products` table
   (operation **Select**, sorted by `price`, limit 10).

# Check in the database

```bash
docker exec n8n-db-postgres psql -U postgres -d ecommerce -c "SELECT * FROM n8n_products"
```

# Clean up

```bash
docker exec n8n-db-postgres psql -U postgres -d ecommerce -c "DROP TABLE n8n_products"
```
