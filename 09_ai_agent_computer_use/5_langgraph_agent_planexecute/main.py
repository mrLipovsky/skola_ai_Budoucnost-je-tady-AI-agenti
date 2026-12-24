"""Plan-Execute computer-use agent — LangGraph + MCP 2026-07-28 + a local model.

    uv run main.py --task "Open Notepad and write 'Hello world'. Save it as C:\\Users\\Lukas\\Documents\\aaa.txt." \
        --max-replans 10 --max-execution-iterations 5

Needs (see ../README.md):
    ../0_infra              LiteLLM gateway on :4200 (aliases `agent` and `planner`), LM Studio
    ../2_mcp_cu_server      running INSIDE the machine to control (MCP_SERVER_URL)
    ../3_server_omniparser  recommended (OMNIPARSER_URL)
"""

from __future__ import annotations

import argparse
import asyncio
import os
from datetime import datetime

from dotenv import load_dotenv
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning

from graph import build_graph
from model import get_model
from utils.hierarchical_logger import initialize_hierarchical_logger
from visualizer import visualize

load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp")
OMNIPARSER_URL = os.getenv("OMNIPARSER_URL", "http://127.0.0.1:8500/parse")


async def run(task: str, max_replans: int, max_execution_iterations: int, log_dir: str, session_id: str | None) -> None:
    print("=" * 70)
    print(f"📋 task: {task}")
    print(f"🔁 max replans: {max_replans}   max attempts per step: {max_execution_iterations}")
    print(f"🔌 MCP: {MCP_SERVER_URL}   OmniParser: {OMNIPARSER_URL}")
    print("=" * 70)

    session_id = session_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    h = initialize_hierarchical_logger(session_id=session_id, log_dir=log_dir)

    # ONE MCP connection for the whole run. There is no session under
    # 2026-07-28 - holding `async with` only reuses the HTTP connection.
    async with MCPAdapter(MCP_SERVER_URL) as mcp:
        # Two JOBS on the gateway. Same model today; the point is that they
        # are two lines in ../0_infra/litellm_config.yaml, not two files here.
        graph = await build_graph(mcp, operator=get_model("agent"), planner=get_model("planner"), omniparser_url=OMNIPARSER_URL)
        visualize(graph, "graph.png")

        initial = {
            "messages": [],
            "task": task,
            "plan": [],
            "screen": None,
            "screen_size": None,
            "execution_iterations": 0,
            "max_execution_iterations": max_execution_iterations,
            "replan_count": 0,
            "max_replans": max_replans,
            "task_completed": False,
            "should_continue": True,
            "big_cycle_count": 0,
            "node_step_count": 0,
        }
        # plan + (execute + replan) per replan round, plus slack. The execute
        # subgraph has its own recursion limit.
        config = {"recursion_limit": 2 * (max_replans + 1) * 8 + 10}

        final: dict = dict(initial)
        async for event in graph.astream(initial, config=config, stream_mode="updates"):
            for _node, update in event.items():
                final.update(update or {})

    print("\n" + "=" * 70)
    print(f"🏁 {'COMPLETED' if final.get('task_completed') else 'NOT completed'} · "
          f"{final.get('big_cycle_count', 0)} plan/execute/replan cycle(s) · {final.get('node_step_count', 0)} node steps")
    h.finalize_session(bool(final.get("task_completed")))
    print(f"📁 logs: {h.session_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Plan-Execute computer-use agent")
    ap.add_argument("--task", required=True)
    ap.add_argument("--max-replans", type=int, default=10, help="replan rounds; the replanner runs after EVERY step")
    ap.add_argument("--max-execution-iterations", type=int, default=10, help="ReAct attempts per plan step")
    ap.add_argument("--log-dir", default="agent_logs_planexecute")
    ap.add_argument("--session-id", default=None)
    a = ap.parse_args()
    asyncio.run(run(a.task, a.max_replans, a.max_execution_iterations, a.log_dir, a.session_id))
