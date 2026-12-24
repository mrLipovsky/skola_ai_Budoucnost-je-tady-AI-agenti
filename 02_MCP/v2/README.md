# Lesson 2 — MCP (Model Context Protocol)

MCP **2026-07-28** ("MCP v2") — the stateless protocol — taught across all three
Python server APIs, each as a working **server + client** pair.

> Planning document: [`SYLLABUS.md`](./SYLLABUS.md)
> Feature matrix: [`COMPARISON.md`](./COMPARISON.md)

---

## Why this is a rewrite, not an update

The 2026-07-28 revision turned MCP from a *stateful, bidirectional session
protocol* into a *stateless request/response protocol*:

- no `initialize` handshake, no `notifications/initialized`
- no protocol-level sessions, no `Mcp-Session-Id`
- Sampling, Roots and Logging **deprecated**
- server-initiated requests replaced by **MRTR** (Multi Round-Trip Requests)

Most of `Version_2/2_MCP` teaches the previous era. Its very first line of code,
`from mcp.server.fastmcp import FastMCP`, **no longer imports** on the current
SDK.

---

## The three APIs

| # | Server | Client | Package |
|---|---|---|---|
| 1 | `from fastmcp import FastMCP` | `from fastmcp import Client` | `fastmcp==4.1.0` |
| 2 | `from mcp.server import MCPServer` | `from mcp.client import Client` | `mcp==2.0.0` |
| 3 | `from mcp.server import Server` | `from mcp.client.session import ClientSession` | `mcp==2.0.0` |

⚠️ **`fastmcp` must be 4.x.** Version 3.x pins `mcp<2.0` — it speaks the *old*
protocol and cannot even be installed next to `mcp` 2.0.0. See
[`COMPARISON.md`](./COMPARISON.md#version-trap).

---

## Chapters

| Ch | Topic | APIs | Status |
|---|---|---|---|
| [0](./0_WHATS_NEW/) | What changed, and why | — | ✅ |
| [1](./1_BASICS/) | Basics: transports, server, tools, resources, prompts, context | all 3 | ✅ 7 lessons × 3 APIs |
| [2](./2_TRANSFORMS/) | Transforms: tool search, resources/prompts as tools | FastMCP | ✅ 3 lessons |
| [3](./3_SKILLS/) | Skills | FastMCP | ✅ |
| [4](./4_VERSIONING/) | Component versioning | FastMCP | ✅ |
| [5](./5_AUTH/) | Authentication & authorization | FastMCP + MCPServer | ✅ 2 lessons |
| [6](./6_MCP_V2_PROTOCOL/) | The v2 protocol | mixed | ✅ all 6 lessons |
| [7](./7_STATEFUL_BROWSER/) | ⭐ Stateful apps on a stateless protocol (Playwright) | MCPServer | ✅ all 5 lessons |
| [8](./8_MIGRATION/) | Migration & deprecations | — | ✅ |

Chapters 2–4 are FastMCP-only because those features **do not exist** in the
official SDK. Rather than fake a comparison, 2.1 ships a hand-rolled equivalent
([`NOT_SUPPORTED.md`](./2_TRANSFORMS/NOT_SUPPORTED.md)) so you can measure what
FastMCP is doing for you.

### Verification status

**All 8 chapters complete. 37 runnable projects, all tested.**

```bash
python3 run_tests.py             # everything
python3 run_tests.py --offline   # skip the 2 lessons needing network/Chromium
python3 run_tests.py 1_BASICS    # one chapter
```

```
passed=46  failed=0  skipped=0
```

[`run_tests.py`](./run_tests.py) runs every lesson's `client.py` and asserts the
**output content** — 133 assertions such as `protocol: 2026-07-28`,
`WITH tool search:    3 tools`, `has expired or does not exist` — not merely that
the process exited 0. It starts and stops background servers for the 12
HTTP-based runs, and fails a lesson whose output contains a traceback.
Lesson 1.1 has two clients per API (`client_stdio.py`, `client_http.py`), so it
counts as 9 runs.

Three extra checks cover claims no single lesson proves:

| Check | Asserts |
|---|---|
| cross-client interop, stdio | all **9** client × server combinations return `5` over real stdio |
| cross-client interop, Streamable HTTP | the same **9** combinations over HTTP |
| mounted app | each `1.1/*/app.py` serves `/healthz` beside the mounted MCP endpoint |

**Not covered by the suite** (no executable surface): the five docs-only
chapters (0, 7.0, 7.1, 7.4, 8); the illustrative hand-rolled snippet in
[`NOT_SUPPORTED.md`](./2_TRANSFORMS/NOT_SUPPORTED.md); and the GitHub OAuth
variant in 5.1, which needs real credentials and is documented rather than
shipped.

Chapter 1 is built in **all three APIs** throughout. Chapters 5–7 use the API
that best shows the point (and say which, and why) rather than padding with
near-identical thirds — except 5.2, which is deliberately built twice because
the *difference* is the lesson.

---

## Running a lesson

Every API folder is a self-contained `uv` project with a `server.py` and a
`client.py` (lesson 1.1 has `client_stdio.py` and `client_http.py` instead):

```bash
cd 1_BASICS/3_tools/1_fastmcp
uv sync
uv run python client.py      # spawns server.py over stdio and drives it
```

Run the server on its own (for MCP Inspector, Claude Desktop, etc.):

```bash
uv run python server.py
```

**Any client talks to any server** — that is the entire point of a protocol.
Each `COMPARISON.md` includes a cross-check proving it.

## Requirements

- Python 3.12 (each project pins `.python-version`)
- [`uv`](https://docs.astral.sh/uv/)
- No API keys and no network for chapters 0–6 and 8. Chapter 7 downloads a
  Chromium build on first run; chapter 5 has an optional GitHub OAuth path.
