import logging
import math
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

logger = logging.getLogger(__name__)

# The only names an expression can use. No builtins, so no open() or import.
SAFE_NAMES = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "pow": pow,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "pi": math.pi,
    "e": math.e,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
}


async def calculate(
    expression: Annotated[
        str,
        Field(description="Mathematical expression to evaluate, e.g. '2 + 2', 'sqrt(16)', 'pi * 5**2'"),
    ],
) -> str:
    """Perform mathematical calculations using Python expressions."""
    # Models often write powers as 5^2. In Python ^ is XOR (5^2 == 7), so a
    # circle of radius 5 would get an area of 21.99. Read ^ as a power.
    python_expression = expression.replace("^", "**")
    try:
        result = eval(python_expression, {"__builtins__": {}}, SAFE_NAMES)
    except Exception as e:
        # Raise ToolError, do not return a string: the SDK turns it into a
        # result with isError=true, and the model reads the message and tries
        # again. Any OTHER exception counts as a crash, and the model sees only
        # "Error executing tool calculator", without the reason.
        raise ToolError(f"cannot evaluate '{expression}': {e}") from e

    logger.info("calculated %s = %s", expression, result)
    return f"Result: {result}"
