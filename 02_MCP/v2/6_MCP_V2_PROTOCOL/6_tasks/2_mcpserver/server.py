"""6.6 Tasks — an EXTENSION, no longer core protocol.

In 2026-07-28 tasks moved out of the core spec into the official extension
`io.modelcontextprotocol/tasks`. The redesign:

  * polling via `tasks/get`   (the blocking `tasks/result` is gone)
  * `tasks/update` for client -> server input
  * `tasks/list` removed
  * servers may hand back a task handle UNSOLICITED — no per-request opt-in

Extensions are how the SDK models any additive method. You subclass
`Extension`, give it a reverse-DNS `identifier`, and contribute:

    tools()      -> ToolBinding      extra tools
    resources()  -> ResourceBinding  extra resources
    methods()    -> MethodBinding    NEW request methods, e.g. tasks/get

The identifier is advertised under ServerCapabilities.extensions, so clients
can discover support via server/discover.

Note how this composes with chapter 6.1: a task id IS a server-minted handle.

    uv run python server.py
"""

import asyncio
import secrets
import time

import mcp_types as types
from mcp.server import MCPServer
from mcp.server.extension import Extension, MethodBinding, ToolBinding
from pydantic import BaseModel

# ------------------------------------------------------------------ state
JOBS: dict[str, dict] = {}


async def _run(task_id: str, pages: int) -> None:
    """Pretend to build a long report."""
    for i in range(pages):
        await asyncio.sleep(0.3)
        JOBS[task_id]["progress"] = i + 1
    JOBS[task_id]["status"] = "completed"
    JOBS[task_id]["result"] = f"report with {pages} pages"


class TaskHandle(BaseModel):
    """A task handle — the same idea as any other server-minted handle (6.1)."""

    task_id: str
    status: str


async def start_report(pages: int = 3) -> TaskHandle:
    """Start a long-running report. Returns a task handle to poll with tasks/get."""
    task_id = "tsk_" + secrets.token_urlsafe(12)
    JOBS[task_id] = {
        "status": "working",
        "progress": 0,
        "total": pages,
        "result": None,
        "created": time.time(),
    }
    # NOTE: this tool must be `async`. A sync function has no running event
    # loop, and create_task() fails with "no running event loop".
    asyncio.create_task(_run(task_id, pages))
    # NOTE: a bare `-> dict` would produce no outputSchema and the client would
    # see structured_content = None. Same trap as lesson 6.1.
    return TaskHandle(task_id=task_id, status="working")


# ------------------------------------------------------------------ tasks/get
class TaskGetParams(types.RequestParams):
    """Params for tasks/get."""

    task_id: str


class TaskStatus(types.Result):
    """Result of tasks/get.

    NOTE: an extension method's return value must be a `types.Result`, not a
    bare BaseModel — every 2026-07-28 result carries `resultType` and `_meta`.
    Returning a plain BaseModel fails validation with an opaque
    "Invalid request parameters".
    """

    task_id: str
    status: str
    progress: int
    total: int
    result: str | None = None


async def handle_task_get(ctx, params: TaskGetParams) -> TaskStatus:
    job = JOBS.get(params.task_id)
    if job is None:
        raise ValueError(f"unknown task: {params.task_id}")
    return TaskStatus(
        task_id=params.task_id,
        status=job["status"],
        progress=job["progress"],
        total=job["total"],
        result=job["result"],
    )


class TasksExtension(Extension):
    """A minimal stand-in for io.modelcontextprotocol/tasks."""

    identifier = "com.example/tasks-demo"

    def tools(self):
        return [ToolBinding(fn=start_report)]

    def methods(self):
        return [
            MethodBinding(
                method="tasks/get",
                params_type=TaskGetParams,
                handler=handle_task_get,
            )
        ]


server = MCPServer(
    "tasks-demo",
    instructions="Demonstrates the tasks extension pattern.",
    extensions=[TasksExtension()],
)


if __name__ == "__main__":
    server.run(transport="stdio")
