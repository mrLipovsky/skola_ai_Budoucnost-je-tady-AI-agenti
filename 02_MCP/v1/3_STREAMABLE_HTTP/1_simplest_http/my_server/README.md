# Run

1. In this folder run command

```bash
uv run -m server
```

## Alternative run [obsolete]

```bash
uv venv
source .venv/bin/activate
uv sync
```

2. Move one level up in folder structure

```bash
cd ..
python -m my_server
```

# Use with the Claude Desktop app

The server is a **Streamable HTTP** MCP server. When you run it (`uv run -m server`)
it listens on **plain HTTP**, port **8002**, and the MCP endpoint is at path **`/mcp/`**.

So the URL Claude has to connect to is:

```
http://localhost:8002/mcp/
```

Claude Desktop's config file speaks stdio, so bridge the HTTP server with
[`mcp-remote`](https://www.npmjs.com/package/mcp-remote).

1. Start the server (from this folder):

```bash
uv run -m server
```

2. Open the Desktop config file:

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`

3. Add the server under `mcpServers` (`--allow-http` is required because
   `mcp-remote` defaults to HTTPS-only):

```json
{
  "mcpServers": {
    "stock": {
      "command": "npx",
      "args": ["mcp-remote", "http://localhost:8002/mcp/", "--allow-http"]
    }
  }
}
```

4. Fully quit and reopen Claude Desktop. The `get_stock_price` and
   `get_dividend_date` tools should now be available.

## Common connection mistakes

The URL must be exactly `http://localhost:8002/mcp/`. It fails if you:

- use **`https://`** — the server runs plain HTTP unless you set the
  `SSL_CERTFILE` / `SSL_KEYFILE` env vars (and even then the cert is self-signed);
- use **`0.0.0.0`** — that is the *bind* address the server listens on, not an
  address to connect *to*; use `localhost` (or `127.0.0.1`);
- **omit the `/mcp/` path**, or drop its **trailing slash** (`/mcp` just
  307-redirects to `/mcp/`).

> Note: a URL added through Claude Desktop / claude.ai **Settings → Connectors**
> is validated from Anthropic's cloud, which cannot reach your `localhost`.
> For a locally running server use the `mcp-remote` bridge above instead.
