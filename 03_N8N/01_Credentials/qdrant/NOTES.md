# Prerequisite

> n8n runs in a container, so `localhost` / `127.0.0.1` is the n8n container itself.
> Use `host.docker.internal` + the HOST port of the database. Do not use the IP address of your computer.

# Notes

Qdrant URL - `http://host.docker.internal:6335` (host port of `04_N8N/databases`, not the default 6333)

API Key - empty

Vector Store Node: https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.vectorstoreqdrant/

UI - `http://localhost:6335/dashboard` (in your browser, so here `localhost` is right)
