# Prerequisite

> n8n runs in a container, so `localhost` / `127.0.0.1` is the n8n container itself.
> Use `host.docker.internal` + the HOST port of the database. Do not use the IP address of your computer.

# Notes

No username
No password
Url = `http://host.docker.internal:9200`

Security is off in the local `04_N8N/databases` stack (`xpack.security.enabled=false`).

# N8N documentation

Credentials:
https://docs.n8n.io/integrations/builtin/credentials/elasticsearch/
