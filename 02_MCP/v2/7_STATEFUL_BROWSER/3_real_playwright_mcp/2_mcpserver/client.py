"""7.3 — Talk to the REAL @playwright/mcp.

This is the third-party server already configured in this repo's .mcp.json as
`playwright-ai-agents-course`. We connect to it as an ordinary MCP client and
ask two questions:

  1. Which protocol era does it speak?
  2. How does it model browser lifetime — sessions, or handles?

There is no server.py here: the server is `npx @playwright/mcp@latest`.
First run downloads the package.

    uv run python client.py
"""

import asyncio

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client

PARAMS = StdioServerParameters(
    command="npx",
    args=["@playwright/mcp@latest", "--isolated", "--headless"],
)


async def main() -> None:
    # mode="auto" (the default) probes server/discover first and falls back to
    # the legacy initialize handshake for pre-2026 servers. That fallback is
    # exactly what lets us talk to servers that have not migrated yet.
    async with Client(stdio_client(PARAMS)) as client:
        print("negotiated protocol:", client.protocol_version)
        info = client.server_info
        print("server:", f"{info.name} {info.version}" if info else None)

        listed = await client.list_tools()
        print(f"\n{len(listed.tools)} tools:")
        for t in listed.tools:
            print(f"  - {t.name}")

        # Does ANY tool take a browser/session/context handle?
        handle_args: list[str] = []
        for t in listed.tools:
            props = (t.input_schema or {}).get("properties", {})
            for arg in props:
                if any(k in arg.lower() for k in ("browser", "session", "context", "tab")):
                    handle_args.append(f"{t.name}.{arg}")

        print("\nhandle-shaped arguments found:", handle_args or "NONE")

        # Drive it across two independent calls and see whether state survives.
        print("\n--- two separate calls, offline data: URL ---")
        page = "data:text/html,<title>Handle Test</title><h1>hello</h1>"
        nav = await client.call_tool("browser_navigate", {"url": page})
        print("navigate ->", nav.content[0].text[:160].replace("\n", " "))

        snap = await client.call_tool("browser_snapshot", {})
        print("snapshot ->", snap.content[0].text[:160].replace("\n", " "))


if __name__ == "__main__":
    asyncio.run(main())
