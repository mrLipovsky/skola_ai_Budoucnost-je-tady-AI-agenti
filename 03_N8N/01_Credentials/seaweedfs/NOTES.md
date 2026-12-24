# Prerequisite

> n8n runs in a container, so `localhost` / `127.0.0.1` is the n8n container itself.
> Use `host.docker.internal` + the HOST port of the database. Do not use the IP address of your computer.

# Notes

SeaweedFS speaks the S3 API, so the credential type is **S3**.

S3 Endpoint: `http://host.docker.internal:8333`
Region: `us-east-1`
Access Key ID: `admin`
Secret Access Key: `password123`
Force Path Style: TRUE

Values come from `04_N8N/databases/init/s3.json` (the same in `Version_3/03_DB/2_ecommerce`).

S3 Credentials: https://docs.n8n.io/integrations/builtin/credentials/s3/
