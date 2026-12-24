"""Component versioning  (FastMCP 3.0.0+).

Two implementations of ONE tool name, living side by side:

    @mcp.tool(version="1.0")   def shipping_quote(weight_kg)
    @mcp.tool(version="2.0")   def shipping_quote(weight_kg, express=False)

⚠️ ALL-OR-NOTHING: for a given name you must version every implementation or
none. Mixing a versioned and an unversioned component with the same name
raises ValueError.

⚠️ NOT the same as PROTOCOL versioning (chapter 6). This is YOUR api surface;
that is the wire format.

Comparison is semantic for PEP 440 values ("1" < "2" < "10"), lexicographic
otherwise (e.g. ISO dates).
"""

from fastmcp import FastMCP

mcp = FastMCP("versioned")


@mcp.tool(version="1.0")
def shipping_quote(weight_kg: float) -> str:
    """Quote shipping for a parcel."""
    return f"v1: {weight_kg * 2.5:.2f} EUR"


@mcp.tool(version="2.0")
def shipping_quote(weight_kg: float, express: bool = False) -> str:  # noqa: F811
    """Quote shipping for a parcel, optionally express."""
    base = weight_kg * 2.5
    if express:
        base *= 1.8
    return f"v2: {base:.2f} EUR (express={express})"


if __name__ == "__main__":
    mcp.run(show_banner=False)
