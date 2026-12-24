"""Printing helpers shared by every demo in this lesson.

All demos drive the agent the same way, so keeping the plumbing here lets each
file show only the part that matters: the backend setup.
"""

from typing import Any

from langchain_core.messages import ToolMessage
from langgraph.store.base import BaseStore

# deepagents raises the LangGraph recursion limit to 9999 (frontier models run
# many steps). A confused local model would loop for an hour, so cap it.
BASE_CONFIG: dict[str, Any] = {"recursion_limit": 50}


def title(text: str) -> None:
    """Print a section header."""
    print(f"\n{'=' * 72}\n{text}\n{'=' * 72}")


def run(
    agent: Any,
    prompt: str,
    *,
    files: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send one user message, print every tool call, return the final state.

    `files` pre-populates the state filesystem - that is how you hand a
    scratchpad from one agent to another (see 5_two_agents_scratchpad.py).
    """
    state: dict[str, Any] = {"messages": [{"role": "user", "content": prompt}]}
    if files is not None:
        state["files"] = files

    print(f"\n> {prompt}")
    result: dict[str, Any] = {}
    for step in agent.stream(
        state,
        stream_mode="values",
        config={**BASE_CONFIG, **(config or {})},
    ):
        result = step
        message = step["messages"][-1]
        for call in getattr(message, "tool_calls", None) or []:
            print(f"  [tool]   {call['name']}({str(call['args'])[:90]})")
        if isinstance(message, ToolMessage):
            print(f"  [result] {str(message.content)[:90]}")

    print(f"  [answer] {result['messages'][-1].content}")
    return result


def show_state_files(result: dict[str, Any]) -> None:
    """Print the files that live in the agent's LangGraph state."""
    files = result.get("files", {})
    print(f"\n  --- state ({len(files)} file(s)) ---")
    for path, data in sorted(files.items()):
        print(f"  {path}: {str(data.get('content'))[:70]!r}")


def show_store_files(store: BaseStore, namespace: tuple[str, ...]) -> None:
    """Print the files that live in a LangGraph store namespace."""
    items = store.search(namespace)
    print(f"\n  --- store {namespace} ({len(items)} file(s)) ---")
    for item in items:
        print(f"  {item.key}: {str(item.value.get('content'))[:70]!r}")


def show_disk_files(root: Any) -> None:
    """Print the real files on disk under `root`."""
    paths = [p for p in sorted(root.rglob("*")) if p.is_file()]
    print(f"\n  --- disk {root.name}/ ({len(paths)} file(s)) ---")
    for path in paths:
        print(f"  {path.relative_to(root)}: {path.read_text()[:70]!r}")
