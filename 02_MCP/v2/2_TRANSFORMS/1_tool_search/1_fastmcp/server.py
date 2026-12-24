"""60 tools behind a Tool Search transform  (FastMCP 3.1.0+).

The transform REPLACES the catalogue in tools/list with two synthetic tools:

    search_tools(query)   -> find matching tools, with full definitions
    call_tool(name, args) -> invoke any tool it found

The original 60 tools stay fully callable — the transform controls DISCOVERY,
not access. Search results still respect authorization and visibility filters.

    RegexSearchTransform  - substring/regex, zero overhead
    BM25SearchTransform   - Okapi BM25 relevance ranking, better for
                            natural-language queries

Not available in the official SDK: there is no tool-search code in mcp 2.0.0.
See NOT_SUPPORTED.md for a hand-rolled equivalent.
"""

from catalogue import build
from fastmcp.server.transforms.search import RegexSearchTransform

mcp = build(
    "catalogue-searchable",
    transforms=[
        RegexSearchTransform(
            max_results=5,
            # Tools pinned here stay visible alongside the synthetic ones.
            always_visible=["monitoring_heartbeat"],
        )
    ],
)

if __name__ == "__main__":
    mcp.run(show_banner=False)
