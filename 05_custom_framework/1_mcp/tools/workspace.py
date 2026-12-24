"""The one folder the file tools and python_repl work in.

Every relative path a model sends ("data1.txt", "./out/report.md") is resolved
against this folder, and a path that leaves it ("../server.py", "/etc/hosts")
is refused. So the agent's files land in one place, and not next to server.py.
"""

import os
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

WORKSPACE = Path(
    os.getenv("MCP_WORKSPACE", Path(__file__).resolve().parent.parent / "workspace")
).resolve()


def ensure_workspace() -> Path:
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    return WORKSPACE


def resolve(path: str) -> Path:
    """Map a path from the model to a real path inside the workspace."""
    target = (WORKSPACE / path).resolve()
    if not target.is_relative_to(WORKSPACE):
        # Say what to do instead, so the model can fix the call by itself.
        raise ToolError(
            f"'{path}' is outside the workspace. Use a relative path such as 'notes.txt'."
        )
    return target
