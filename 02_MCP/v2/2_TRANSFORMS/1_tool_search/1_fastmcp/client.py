"""Compare the tool catalogue with and without the search transform."""

import asyncio
import json

from fastmcp import Client


def schema_cost(tools) -> int:
    """Rough token proxy: characters of JSON the client must hold."""
    return sum(
        # mcp 2.0.0 renamed inputSchema -> input_schema (the old name warns).
        len(json.dumps({"name": t.name, "description": t.description, "schema": t.input_schema}))
        for t in tools
    )


async def main() -> None:
    async with Client("server_plain.py") as plain:
        tools = await plain.list_tools()
        print(f"WITHOUT tool search: {len(tools)} tools, ~{schema_cost(tools):,} chars of schema")

    async with Client("server.py") as searchable:
        tools = await searchable.list_tools()
        names = [t.name for t in tools]
        print(f"WITH tool search:    {len(tools)} tools, ~{schema_cost(tools):,} chars of schema")
        print("  exposed:", names)

        # Discover on demand.
        # NOTE: RegexSearchTransform's search tool takes `pattern` (a regex),
        # not `query`. BM25SearchTransform uses a different argument name —
        # check list_tools() rather than assuming.
        found = await searchable.call_tool("search_tools", {"pattern": "invoice"})
        matches = found.data if found.data is not None else found.content[0].text
        print("\nsearch_tools(pattern='invoice') ->")
        print(" ", str(matches)[:300])

        # Then invoke through the synthetic call_tool.
        ran = await searchable.call_tool(
            "call_tool",
            {"name": "billing_create_invoice", "arguments": {"target": "ACME"}},
        )
        print("\ncall_tool(billing_create_invoice) ->", ran.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
