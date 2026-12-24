import logging
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from .workspace import resolve

logger = logging.getLogger(__name__)


async def read_file(
    path: Annotated[str, Field(description="Path of the file to read, relative to the workspace")],
) -> str:
    """Read contents of a file."""
    file_path = resolve(path)
    if not file_path.exists():
        raise ToolError(f"file '{path}' does not exist. Call list_files to see what exists.")
    if not file_path.is_file():
        raise ToolError(f"'{path}' is not a file")

    content = file_path.read_text(encoding="utf-8")
    logger.info("read %s (%d chars)", path, len(content))
    return content


async def write_file(
    path: Annotated[str, Field(description="Path of the file to write, relative to the workspace")],
    content: Annotated[str, Field(description="Content to write to the file")],
) -> str:
    """Write or overwrite contents to a file. Missing folders are created."""
    file_path = resolve(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")

    logger.info("wrote %s (%d chars)", path, len(content))
    return f"Successfully wrote {len(content)} characters to '{path}'"


async def list_files(
    directory: Annotated[
        str, Field(description="Directory to list, relative to the workspace")
    ] = ".",
) -> str:
    """List files in a directory."""
    dir_path = resolve(directory)
    if not dir_path.exists():
        raise ToolError(f"directory '{directory}' does not exist")
    if not dir_path.is_dir():
        raise ToolError(f"'{directory}' is not a directory")

    items = []
    for item in sorted(dir_path.iterdir()):
        if item.is_dir():
            items.append(f"[DIR]  {item.name}/")
        else:
            items.append(f"[FILE] {item.name} ({item.stat().st_size} bytes)")

    if not items:
        return f"Directory '{directory}' is empty"
    return f"Contents of '{directory}':\n" + "\n".join(items)
