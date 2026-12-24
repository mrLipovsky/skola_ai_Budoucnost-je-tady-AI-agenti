# Lesson 5 — A custom agent framework

Three agent patterns — **ReAct**, **Plan-Execute** and **Workflow** — built
from scratch, without LangChain or any other agent framework. The only
libraries are the OpenAI SDK (to talk to a model), the official MCP SDK (to
talk to tools) and Instructor (for structured output).

## The parts

| Folder | What it is | Port |
|---|---|---|
| [`1_mcp`](./1_mcp) | MCP v2 server with 7 tools, built with `MCPServer` (`mcp` 2.3.0) | `:8002/mcp` |
| [`2_ai_framework`](./2_ai_framework) | the agents, `LLMClient` and `MCPClient`, 19 examples | — |
| AI gateway (separate repo) | LiteLLM from `~/Projects/Github/lukaskellerstein/ai-gateway/litellm` | `:24000` |

```
                 ┌──────────────► AI gateway (LiteLLM) :24000 ──► Unsloth Studio
                 │  OpenAI SDK         alias unsloth-gemma4-26b      Gemma 4 26B A4B
2_ai_framework ──┤
   (agents)      │  mcp.client.Client
                 └──────────────► 1_mcp (MCPServer) :8002/mcp ──► calculator, web_search,
                       MCP v2                                     files, python_repl, wolfram_alpha
```

The framework asks the gateway for an **alias**, never for an engine. To use
another model, set `MODEL_NAME` to another alias the gateway serves. The code
does not change.

## Run it

Three terminals, in this order:

```bash
# 1. The AI gateway (if it does not run already)
cd ~/Projects/Github/lukaskellerstein/ai-gateway/litellm && podman compose up -d

# 2. The MCP tools server
cd 1_mcp && uv sync && uv run python server.py

# 3. An example
cd 2_ai_framework && uv sync
uv run -m src.examples.react.circle_area_calculation
```

The examples that search the web need `TAVILY_API_KEY`, and the ones that ask
Wolfram Alpha need `WOLFRAM_APP_ID`. Both are keys of the MCP server, see
[`1_mcp/.env.example`](./1_mcp/.env.example).

## What changed in Version_3

| | Version_2 | Version_3 |
|---|---|---|
| Model access | own LiteLLM + Postgres in `0_litellm/`, cloud aliases (`oai-gpt-4.1-nano`) | the shared AI gateway, local alias `unsloth-gemma4-26b` |
| MCP server | MCP v1, low-level `Server` + hand-wired Starlette | MCP v2 (2026-07-28), `MCPServer` |
| MCP client | `streamablehttp_client` + `ClientSession` + `initialize()` | `mcp.client.Client(url)`, no handshake, no session |
| Model per example | hard-coded `model="oai-..."` in 19 files | `MODEL_NAME`, one place |
| Files the agents write | wherever the server started | `1_mcp/workspace/` |
