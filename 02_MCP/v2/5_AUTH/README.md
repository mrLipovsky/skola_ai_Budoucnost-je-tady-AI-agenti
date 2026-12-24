# Chapter 5 — Authentication & authorization

| Lesson | Topic |
|---|---|
| [5.1](./1_authentication/) | Who are you? (JWT, OAuth models) |
| [5.2](./2_authorization/) | What may you do? ⭐ **the sharpest API difference in the course** |

Auth needs **HTTP** — a bearer token has nowhere to live on stdio. Every server
here runs Streamable HTTP.

Both lessons run fully offline: `keys.py` generates a throwaway RSA keypair into
`key.json` (gitignored) so the server can verify what the client mints. In
production the private key lives with your identity provider and the server
only ever sees the public key.

---

## 5.1 — Authentication

```bash
cd 1_authentication/1_fastmcp && uv sync
uv run python server.py      # terminal 1
uv run python client.py      # terminal 2
```

```
--- with a valid token ---
whoami    -> subject=alice scopes=['read']
list_books-> ["Dune","Neuromancer"]

--- with no token ---
refused: MCPError Server returned an error response
```

FastMCP's four models:

| Model | Class | Use when |
|---|---|---|
| Token verification | `JWTVerifier` | tokens are minted elsewhere (what we use here) |
| Remote OAuth + DCR | `RemoteAuthProvider` | your IdP supports Dynamic Client Registration (WorkOS…) |
| OAuth Proxy | `GitHubProvider`, `GoogleProvider`, `AzureProvider` | provider has **no** DCR — the proxy shows MCP clients a DCR-compliant face |
| Full OAuth server | — | you really must own the whole flow |
| Several at once | `MultiAuth` | accept tokens from multiple issuers |

The official SDK has `auth=AuthSettings`, `token_verifier=` and
`auth_server_provider=` — real, but far less batteries-included: there are no
per-provider classes, so GitHub/Google/Azure are yours to wire up.

### Using GitHub instead (needs a real OAuth app)

```python
from fastmcp.server.auth.providers.github import GitHubProvider

auth = GitHubProvider(
    client_id=os.environ["GITHUB_CLIENT_ID"],
    client_secret=os.environ["GITHUB_CLIENT_SECRET"],
    base_url="https://your-server.example.com",
)
mcp = FastMCP("secure-library", auth=auth)
```

Register the app at github.com/settings/developers with callback
`https://your-server.example.com/auth/callback`. Not runnable offline, so it is
documented rather than shipped.

---

## 5.2 — Authorization ⭐

**Run both and compare the tool lists.** That is the whole lesson.

### FastMCP — per-component

```bash
cd 2_authorization/1_fastmcp && uv sync
uv run python server.py && uv run python client.py
```

```
reader (scopes=['read'])
  sees tools:     ['list_books']
  sees resources: []

editor (scopes=['read', 'write'])
  sees tools:     ['add_book', 'list_books']

admin (scopes=['read', 'write', 'admin'])
  sees tools:     ['add_book', 'list_books', 'purge_catalogue', 'rebuild_index']
  sees resources: ['library://secrets']
```

The **catalogue itself changes**. `auth=` controls visibility *and* access:

```python
@mcp.tool(auth=require_scopes("write"))          # one scope
@mcp.tool(auth=require_scopes("admin", "write")) # AND-ed
@mcp.resource("library://secrets", auth=require_scopes("admin"))
```

An unauthorized direct call returns **not-found**, not "denied" — denying by
name would leak that the tool exists.

*(FastMCP 4.0 adds `require_roles(..., extract=…)` for provider-specific role
claims, and `InsufficientScopeError` so a caller learns exactly which scope it
lacks.)*

### MCPServer — server-wide only

```bash
cd 2_authorization/2_mcpserver && uv sync
uv run python server.py && uv run python client.py
```

```
reader (scopes='read')
  sees tools: ['add_book', 'list_books', 'purge_catalogue']
  add_book         -> ERROR: missing required scope: write

admin (scopes='read write admin')
  sees tools: ['add_book', 'list_books', 'purge_catalogue']
  add_book         -> ok: added Ubik
```

**Every caller sees every tool.** `@server.tool()` has no `auth` parameter —
its full signature is `name, title, description, annotations, icons, meta,
structured_output`. The only built-in lever is transport-level and
server-wide:

```python
RequireAuthMiddleware(app, required_scopes=["read"])   # all-or-nothing
```

So per-tool rules must be hand-written inside each body. You get **access
control but not visibility control**, and every tool body now contains
security logic that a reviewer has to check one by one.

### The takeaway

| | FastMCP | MCPServer | low-level |
|---|---|---|---|
| Per-tool scopes | ✅ declarative | ✗ manual, in-body | ✗ manual |
| Hides unauthorized tools | ✅ | ✗ | ✗ |
| Role claims | ✅ `require_roles()` | ✗ | ✗ |
| Tells caller which scope is missing | ✅ `InsufficientScopeError` | you write it | you write it |

If you need per-tool authorization, **the API choice is made for you.**
