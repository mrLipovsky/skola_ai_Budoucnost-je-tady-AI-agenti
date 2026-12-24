# LangFlow API

Bulk import, delete, and backup of the course flows via the LangFlow REST API —
the LangFlow counterpart of [`../../04_N8N/00_N8N-API/`](../../04_N8N/00_N8N-API/README.md).

Tested on LangFlow **1.13.0**.

## Prerequisite

LangFlow running as described in [`../README.md`](../README.md). That setup uses

```
LANGFLOW_AUTO_LOGIN=true
LANGFLOW_SKIP_AUTH_AUTO_LOGIN=true
```

which means the API is usable **without an API key** — no `.env` file is needed.

If you run LangFlow with authentication enabled instead, create an API key in
the UI (**Settings → Langflow API Keys**) and save it into a `.env` file:

```
LANGFLOW_API_KEY=sk-...
# optional, defaults to http://localhost:7860
LANGFLOW_BASE_URL=http://localhost:7860
```

## Swagger

`http://localhost:7860/docs`

## Run the scripts

### Import flows from a folder (recursive)

```bash
uv run flow_manager.py import ../02_Basics
uv run flow_manager.py import ../03-Agents
uv run flow_manager.py import ../04-MCP
```

### Delete all flows

```bash
uv run flow_manager.py delete
```

Asks for confirmation first. LangFlow's built-in starter examples are excluded —
only your own flows are listed and deleted.

### Backup all flows

```bash
uv run flow_manager.py backup ./langflow_backup
```

This creates:

- `./langflow_backup/` - one JSON file per flow (`<name>_<id>.json`)
- `./langflow_backup/backup_summary.json` - backup summary

### Complete Replacement (Delete + Import)

```bash
# Step 1: Delete all existing flows
uv run flow_manager.py delete

# Step 2: Import flows
uv run flow_manager.py import ../02_Basics
uv run flow_manager.py import ../03-Agents
```

## Notes

- **Re-running import creates duplicates** — the script always creates new
  flows (same behavior as the n8n script). Run `delete` first for a clean slate.
- **API keys are not stored in the flow files.** Every `Agent` /
  `Language Model` node references the LangFlow **global variable**
  `OPENAI_API_KEY`. LangFlow creates it on startup from the `OPENAI_API_KEY`
  environment variable of the container, so an imported flow runs at once
  (see [`../README.md`](../README.md#how-the-openai-key-reaches-the-flows)).
- There is no `credentials` command here. Database flows keep their (local,
  course-only) connection strings in the node fields.
