import asyncio
import logging
import os
import sys
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from .workspace import WORKSPACE

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30


async def execute_python(
    code: Annotated[str, Field(description="Python code to execute. Use print() to return values.")],
) -> str:
    """Execute Python code in a separate process. It runs in the workspace folder,
    so files it writes are visible to read_file and list_files. numpy, pandas,
    matplotlib and requests are installed."""
    # A separate process, so a crash or an endless loop cannot take the server
    # down. It is NOT a sandbox: the code can do anything this user can do.
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        code,
        cwd=WORKSPACE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        # Agg draws plots to files only. Without it matplotlib tries to open a window.
        env={**os.environ, "MPLBACKEND": "Agg"},
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise ToolError(f"the code ran longer than {TIMEOUT_SECONDS} seconds and was stopped")

    # A traceback in the user's code is a normal result, not a tool error:
    # the tool did its job, and the model must read the traceback.
    output = stdout.decode()
    if stderr:
        output += ("\n" if output else "") + "STDERR:\n" + stderr.decode()
    if not output:
        output = (
            "Code executed successfully (no output)"
            if process.returncode == 0
            else f"Process exited with code {process.returncode}"
        )

    logger.info("executed %d chars of Python, exit code %s", len(code), process.returncode)
    return output
