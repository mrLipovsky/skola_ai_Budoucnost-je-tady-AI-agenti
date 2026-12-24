# Databases in n8n

These workflows talk to the databases in [`04_N8N/databases`](../../databases/README.md):
five databases with one small online-shop dataset. The full e-commerce project
from the DB lessons ([`Version_3/03_DB/2_ecommerce`](../../../03_DB/2_ecommerce/README.md))
works too: same names, ports and passwords.

| Folder              | Database      | Insert writes to          | Read workflow reads from    |
| ------------------- | ------------- | ------------------------- | --------------------------- |
| `1_postgres`        | PostgreSQL 18 | table `n8n_products`      | table `products`            |
| `2_mongo`           | MongoDB       | collection `n8n_products` | collection `product_reviews` |
| `3_elasticsearch`   | Elasticsearch | index `n8n_products`      | index `products`            |
| `4_qdrant`          | Qdrant        | collection `n8n_products` | collection `product_embeddings` |
| `5_seaweedfs`       | SeaweedFS (S3)| bucket `n8n-images`       | bucket `product-images`     |

Every **insert** workflow writes to its own `n8n_*` sandbox, so the shop data
stays clean. Every **read** workflow reads the real shop data.

## Prerequisites

1. Start the databases. The first start loads the shop data:

   ```bash
   cd Version_3/04_N8N/databases
   docker compose up -d
   ```

2. Create the database credentials in n8n (one command, see
   [`00_N8N-API`](../../00_N8N-API/README.md#creating-credentials-from-a-config-file)).
   The template already holds the local passwords of the databases:

   ```bash
   cd Version_3/04_N8N/00_N8N-API
   uv run workflow_manager.py credentials credentials.config.example.yml
   ```

3. Import this folder. The import links every node to the credential with the
   same name:

   ```bash
   uv run workflow_manager.py import ../02_Basics/03-DB
   ```

## How n8n reaches the databases

n8n runs in its own container. Inside that container, `localhost` and
`127.0.0.1` mean **the n8n container itself**, not your computer. So a
credential with `localhost` can never reach a database.

Use the host name **`host.docker.internal`** and the **host port** of each
database. The name points from the container to your computer, and every
database publishes its port there:

| Credential            | Host                   | Port  | Notes                         |
| --------------------- | ---------------------- | ----- | ----------------------------- |
| Postgres account      | `host.docker.internal` | 5433  | db `ecommerce`, `postgres` / `Heslo_1234`, SSL off |
| MongoDB account       | `host.docker.internal` | 27017 | `admin` / `admin123`, needs `?authSource=admin` |
| Elasticsearch account | `host.docker.internal` | 9200  | no user, no password          |
| QdrantApi account     | `host.docker.internal` | 6335  | no API key                    |
| S3 account            | `host.docker.internal` | 8333  | `admin` / `password123`, force path style |
| Ollama account        | `host.docker.internal` | 11434 | used by the Qdrant workflows  |

Postgres is on **5433** and Qdrant on **6335** (not the default 5432 / 6333),
because other services on the course machine already use the default ports.

Do not use the IP address of your computer. It changes with every network, and a
firewall can block it.

`host.docker.internal` works out of the box on Docker Desktop and Podman. On
Linux with Docker Engine, the `extra_hosts` line in
[`../../docker-compose.yml`](../../docker-compose.yml) adds it.
