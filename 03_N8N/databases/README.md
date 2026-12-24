# Databases for the n8n lessons

Five databases with one small online-shop dataset, for the workflows in
[`02_Basics/03-DB`](../02_Basics/03-DB/README.md) and the database agents in
[`03_Agents`](../03_Agents). One `docker compose up -d` starts them and fills
them with data.

This stack is separate from the n8n stack in [`../docker-compose.yml`](../docker-compose.yml).
Start both.

```bash
cd Version_3/04_N8N/databases
docker compose up -d
```

The first start takes about 30 seconds (Elasticsearch is the slowest). Then:

```bash
docker compose ps -a          # 5 databases "healthy", seed "Exited (0)"
docker compose logs seed      # what the seed loaded
```

## What is inside

| Database      | Holds                                  | Host port | Login                      |
| ------------- | -------------------------------------- | --------- | -------------------------- |
| PostgreSQL 18 | tables `users`, `products`, `orders`, `order_items` | 5433 | `postgres` / `Heslo_1234`, db `ecommerce` |
| MongoDB       | collection `product_reviews` (db `ecommerce`) | 27017 | `admin` / `admin123`  |
| Elasticsearch | index `products`                       | 9200      | none (security off)        |
| Qdrant        | collection `product_embeddings`        | 6335      | none                       |
| SeaweedFS     | buckets `product-images`, `n8n-images` | 8333 (S3) | `admin` / `password123`    |

Each database holds the part of the shop it is good at: rows and joins in
Postgres, nested review documents in MongoDB, full-text search in Elasticsearch,
meaning-based search in Qdrant, and image files in SeaweedFS.

Postgres and Qdrant use 5433 and 6335, not the default ports, so they do not
clash with another Postgres or Qdrant on your computer.

## How the data gets in

```
databases/
├── docker-compose.yml
├── data/                         the dataset (plain JSON + images)
│   ├── products.json             30 products
│   ├── users.json                5 users
│   ├── orders.json               25 orders, with their line items inside
│   ├── reviews.json              139 product reviews
│   ├── product_embeddings.json   30 product vectors for Qdrant
│   └── images/products/<id>/     60 product images (.webp)
└── init/
    ├── postgres.sql              Postgres reads data/*.json itself
    ├── mongo.js                  MongoDB reads data/reviews.json itself
    ├── seed.py                   loads Elasticsearch, Qdrant, SeaweedFS
    └── s3.json                   SeaweedFS users (anonymous read, admin write)
```

- **Postgres and MongoDB** run every file in their `/docker-entrypoint-initdb.d`
  folder on the first start of an empty volume. `postgres.sql` reads the JSON
  with `pg_read_file()`, and `mongo.js` reads it with `fs.readFileSync()`. So
  the data lives only in `data/`, never copied into SQL.
- **Elasticsearch, Qdrant and SeaweedFS** have no such folder. The `seed`
  service runs `seed.py` once after they are healthy, then exits. It uses only
  the Python standard library. A database that already has its data is
  skipped, so a restart never adds duplicates.
- **Qdrant vectors are saved in a file**, so the stack starts without a model.
  They were made with `all-MiniLM-L6-v2` (384 dimensions). To search them, use
  the same model: Ollama `all-minilm:l6-v2` in n8n.

## Reset

`docker compose down -v` deletes all data, including what the workflows
inserted. The next `docker compose up -d` loads `data/` again.

If you change a JSON file in `data/`, reset to load it. If you change products,
the saved vectors in `product_embeddings.json` no longer match them.

## From n8n

n8n runs in its own container, where `localhost` means the n8n container.
Credentials use `host.docker.internal` and the host ports above. See
[`02_Basics/03-DB/README.md`](../02_Basics/03-DB/README.md#how-n8n-reaches-the-databases).

## Relation to the e-commerce project

This is a smaller copy of
[`Version_3/03_DB/2_ecommerce`](../../03_DB/2_ecommerce/README.md) from the
database lessons. It has the same data, database names, ports and passwords, so
the n8n credentials and workflows work with either one. It leaves out the APIs,
the UI, DuckDB, Kibana and the data generator. Because the ports are the same,
run only one of the two stacks at a time.

The product images were generated locally with Stable Diffusion XL by the
e-commerce project; no third-party images are used.
