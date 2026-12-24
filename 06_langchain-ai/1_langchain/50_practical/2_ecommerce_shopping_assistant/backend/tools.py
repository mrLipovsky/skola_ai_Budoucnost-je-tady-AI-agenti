"""Our own tool - it lives in the agent, not in the shop's MCP server.

Size charts are a classic place where a model guesses wrong. A table in
code never does.
"""

from typing import Literal

from langchain.tools import tool

# men's running shoes, the common chart most brands use
US_TO_EU = {7: 40, 7.5: 40.5, 8: 41, 8.5: 42, 9: 42.5, 9.5: 43, 10: 44, 10.5: 44.5, 11: 45, 12: 46}
UK_TO_EU = {6.5: 40, 7: 40.5, 7.5: 41, 8: 42, 8.5: 42.5, 9: 43, 9.5: 44, 10: 44.5, 10.5: 45, 11.5: 46}


@tool
def convert_shoe_size(size: float, system: Literal["US", "UK"]) -> dict:
    """Convert a US or UK men's shoe size to the EU size the shop uses.

    Args:
        size: The size the shopper gave, for example 9.5.
        system: 'US' or 'UK'.
    """
    table = US_TO_EU if system == "US" else UK_TO_EU
    if size not in table:
        return {"error": f"No EU size for {system} {size}. Known: {sorted(table)}"}
    return {"from": f"{system} {size}", "size_eu": table[size]}
