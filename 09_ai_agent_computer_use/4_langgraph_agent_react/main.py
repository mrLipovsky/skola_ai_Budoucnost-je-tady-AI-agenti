"""ReAct computer-use agent — LangGraph + MCP 2026-07-28 + a local model.

    uv run main.py --task "Open Notepad and type 'Hello world'." --max-iterations 20
    uv run main.py                     # interactive: one task per line

Needs (see ../README.md for the full picture):
    ../0_infra            LiteLLM gateway on :4200, LM Studio with the model loaded
    ../2_mcp_cu_server    running INSIDE the machine to control, reachable at MCP_SERVER_URL
    ../3_server_omniparser (recommended) on OMNIPARSER_URL; without it the model
                          gets the raw screenshot and no element list
"""

from __future__ import annotations

import argparse
import asyncio
import os

from dotenv import load_dotenv
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from langchain_core.messages import HumanMessage

from graph import build_graph
from model import get_model
from utils.step_logger import get_step_logger, initialize_step_logger
from visualizer import visualize

load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp")
OMNIPARSER_URL = os.getenv("OMNIPARSER_URL", "http://127.0.0.1:8500/parse")


async def run_task(task: str, max_iterations: int, log_dir: str) -> None:
    print("=" * 70)
    print(f"📋 task: {task}")
    print(f"🔁 max iterations: {max_iterations}   MCP: {MCP_SERVER_URL}   OmniParser: {OMNIPARSER_URL}")
    print("=" * 70)

    initialize_step_logger(log_dir=log_dir)

    # ONE MCP connection for the whole run. There is no session under
    # 2026-07-28 - holding `async with` only reuses the HTTP connection, for
    # the model's tool calls and the harness's screenshots alike.
    async with MCPAdapter(MCP_SERVER_URL) as mcp:
        graph = await build_graph(mcp, get_model("agent"), OMNIPARSER_URL)
        visualize(graph, "graph.png")

        initial = {
            "messages": [HumanMessage(content=task)],
            "screen": None,
            "screen_size": None,
            "iteration": 0,
            "max_iterations": max_iterations,
        }
        # analyze + agent + tools per iteration, plus a little slack.
        config = {"recursion_limit": 3 * max_iterations + 5}

        final_text = None
        async for event in graph.astream(initial, config=config, stream_mode="updates"):
            for _node, update in event.items():
                for m in (update or {}).get("messages", []):
                    if getattr(m, "type", "") == "ai" and not getattr(m, "tool_calls", None) and m.content:
                        final_text = m.content

    print("\n" + "=" * 70)
    print(f"🏁 done. {final_text or '(no final message)'}")
    logger = get_step_logger()
    if logger:
        logger.generate_session_report()
        print(f"📁 logs: {logger.get_session_directory()}")


async def interactive(max_iterations: int, log_dir: str) -> None:
    print("ReAct computer-use agent — interactive. One task per line, 'quit' to exit.")
    while True:
        try:
            task = input("\n👤 task> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if task.lower() in {"quit", "exit", "q"}:
            break
        if task:
            await run_task(task, max_iterations, log_dir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ReAct computer-use agent")
    ap.add_argument("--task", help="what to do; omit for interactive mode")
    ap.add_argument("--max-iterations", type=int, default=15)
    ap.add_argument("--log-dir", default="agent_logs_react")
    args = ap.parse_args()

    if args.task:
        asyncio.run(run_task(args.task, args.max_iterations, args.log_dir))
    else:
        asyncio.run(interactive(args.max_iterations, args.log_dir))
