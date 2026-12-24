# Prerequisite

> n8n runs in a container, so `localhost` / `127.0.0.1` is the n8n container itself.
> Use `host.docker.internal` + the HOST port of the database. Do not use the IP address of your computer.

# Notes

Credential type: **Postgres**

Host: `host.docker.internal`
Database: `ecommerce`
User: `postgres`
Password: `Heslo_1234`
SSL: `Disable`
Port: `5433` (host port of `04_N8N/databases`, not the default 5432)

Values come from `04_N8N/databases/docker-compose.yml` (the same in `Version_3/03_DB/2_ecommerce`).

Postgres credentials: https://docs.n8n.io/integrations/builtin/credentials/postgres/
