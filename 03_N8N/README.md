# Run

## Official

```bash
docker volume create n8n_data

docker run -d --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n
docker run -d --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n:next
```

## Custom

```bash
docker volume create n8n_custom_data
docker build -t n8n-custom .
docker run -d --name n8n-custom -p 5678:5678 -v n8n_custom_data:/home/node/.n8n -e NODE_FUNCTION_ALLOW_EXTERNAL=yahoo-finance2,axios n8n-custom
```

## Docker Compose

Builds the custom image and reuses the existing `n8n_custom_data` volume
(workflows, credentials, and the MCP access token are preserved).

```bash
# stop the old docker-run container first, if it exists
docker rm -f n8n-custom

docker compose up -d
```

# Login

The course instance always uses this owner account (local only, nobody checks
the email):

| Field    | Value          |
| -------- | -------------- |
| Email    | `aaa@bbb.com`  |
| Password | `AiAgents2026` |

On a new, empty volume, n8n asks you to create the owner on the first visit of
http://localhost:5678. Enter the values above.

**Forgot the login?** Reset it. Workflows, credentials and the API key stay:

```bash
docker exec -u node n8n-custom n8n user-management:reset
docker restart n8n-custom

# then create the owner again in the browser, or from the shell:
curl -X POST http://localhost:5678/rest/owner/setup -H 'Content-Type: application/json' \
  -d '{"email":"aaa@bbb.com","firstName":"Course","lastName":"Admin","password":"AiAgents2026"}'
```

# Databases

The database workflows (`02_Basics/03-DB`, the DB agents in `03_Agents`) need
five databases with shop data. They are a separate stack in
[`databases/`](databases/README.md):

```bash
cd databases
docker compose up -d
```

# API

`http://localhost:5678/api/v1/docs/`

# MCP

Two MCP servers are available:

1. **Built-in n8n MCP** — runs inside the n8n instance itself:
   `http://localhost:5678/mcp-server/http` (Bearer token from Settings -> MCP, configured in the repo root `.mcp.json`).
2. **Community n8n-MCP** ([czlonkowski/n8n-mcp](https://github.com/czlonkowski/n8n-mcp)) — separate container from `docker-compose.yml`:
   `http://localhost:3100/mcp` (Bearer token = `N8N_MCP_AUTH_TOKEN` in `.env`; host port 3100 because 3000 is occupied on this machine).

Both servers are configured in the repo root `.mcp.json` (Claude Code loads `.mcp.json` only from the directory it is launched from, so keep sessions starting at the repo root).
