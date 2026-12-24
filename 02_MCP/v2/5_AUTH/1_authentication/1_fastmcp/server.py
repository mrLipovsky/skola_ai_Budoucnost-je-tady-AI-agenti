"""5.1 Authentication — FastMCP with a JWT verifier.

FastMCP offers four authentication models:

  1. Token verification   JWTVerifier      - validate tokens minted elsewhere
  2. Remote OAuth (DCR)   RemoteAuthProvider - providers that support Dynamic
                                               Client Registration (WorkOS…)
  3. OAuth Proxy          GitHubProvider, GoogleProvider, AzureProvider… -
                          bridges providers WITHOUT DCR by presenting a
                          DCR-compliant face to MCP clients
  4. Full OAuth server    implement the whole flow yourself
  + MultiAuth             accept tokens from several issuers

This lesson uses (1) because it needs no network and no accounts.
See README.md for the GitHub OAuth variant.

Auth needs HTTP — a bearer token has nowhere to live on stdio.

    uv run python server.py     # http://127.0.0.1:8030/mcp
"""

from fastmcp import FastMCP
from fastmcp.server.auth.providers.jwt import JWTVerifier
from keys import AUDIENCE, ISSUER, load_or_create

pair = load_or_create()

# The server only needs the PUBLIC key.
auth = JWTVerifier(public_key=pair.public_key, issuer=ISSUER, audience=AUDIENCE)

mcp = FastMCP("secure-library", auth=auth)


@mcp.tool
def whoami() -> str:
    """Return the authenticated subject."""
    from fastmcp.server.dependencies import get_access_token

    token = get_access_token()
    return f"subject={token.client_id} scopes={token.scopes}"


@mcp.tool
def list_books() -> list[str]:
    """List the catalogue. Requires a valid token, any scopes."""
    return ["Dune", "Neuromancer"]


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8030, show_banner=False)
