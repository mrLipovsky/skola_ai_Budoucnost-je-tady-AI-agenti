"""Fraud triage in the terminal: an analyst sits next to the agent and answers at once.
The agent itself is in agent.py.

    uv run main.py              # triage both alerts of the first demo
    uv run main.py ALR-1043     # triage one alert

At night nobody sits there: night_run.py (the CronJob) parks the approvals,
and the analyst answers them in the morning in the fraud queue (server.py).
"""

import sys
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent import TriageReport, build_agent

agent = build_agent(InMemorySaver())  # needed to pause and resume


def log(text: str) -> None:
    # every step with a time stamp: the audit trail a regulator asks for
    print(f"  [{datetime.now():%H:%M:%S}] {text}")


def print_step(message, seen: set) -> None:
    if message.id in seen:  # on resume the paused tool call comes back once more
        return
    seen.add(message.id)
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            log(f"-> {call['name']}({call['args']})")
    elif isinstance(message, ToolMessage):
        log(f"<- {message.name}: {message.content[:120]}")


def ask_analyst(request: dict) -> dict:
    print("\n  !!! APPROVAL NEEDED " + "!" * 40)
    print(f"  {request['description']}")
    print(f"  tool: {request['name']}   args: {request['args']}")
    choice = input("  [a]pprove / [e]dit the reason / [r]eject ? ").strip().lower()
    print()
    if choice == "e":
        reason = input("  new reason: ").strip()
        args = {**request["args"], "reason": reason}
        return {"type": "edit", "edited_action": {"name": request["name"], "args": args}}
    if choice == "r":
        why = input("  why (the agent reads this): ").strip()
        return {"type": "reject", "message": why or "The analyst rejected the block."}
    return {"type": "approve"}


def triage(alert_id: str) -> TriageReport:
    print(f"\n{'=' * 70}\nALERT {alert_id}\n{'=' * 70}")
    config = {"configurable": {"thread_id": alert_id}, "recursion_limit": 30}
    payload = {"messages": [{"role": "user", "content": f"Triage alert {alert_id}."}]}
    report = None
    seen = set()

    while True:
        interrupt = None
        for update in agent.stream(payload, config=config, stream_mode="updates"):
            if "__interrupt__" in update:
                interrupt = update["__interrupt__"][0].value
                continue
            for node_output in update.values():
                for message in (node_output or {}).get("messages", []):
                    print_step(message, seen)
                if node_output and "structured_response" in node_output:
                    report = node_output["structured_response"]

        if interrupt is None:
            return report
        # the agent is paused - the analyst decides, then the run resumes
        decisions = [ask_analyst(r) for r in interrupt["action_requests"]]
        payload = Command(resume={"decisions": decisions})


for alert_id in sys.argv[1:] or ["ALR-1042", "ALR-1043"]:
    report = triage(alert_id)
    print("\nTRIAGE REPORT (structured output):")
    print(report.model_dump_json(indent=2))
