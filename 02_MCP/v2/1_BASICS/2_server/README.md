# 1.2 — The server object

Server identity, and the options that shape how clients see you. How the
client reaches the server (stdio or Streamable HTTP) is lesson
[1.1](../1_transports/).

📖 https://gofastmcp.com/servers/server

## Run

```bash
cd 1_fastmcp && uv sync && uv run python client.py
```

## Notice

- `instructions` is for the LLM: say what the server is **for**.
- `mask_error_details=True` stops internal exception text leaking to clients.
- All three clients expose the same identity accessors: `server_info`,
  `protocol_version`, `instructions`, `server_capabilities`.

See [`COMPARISON.md`](./COMPARISON.md).
