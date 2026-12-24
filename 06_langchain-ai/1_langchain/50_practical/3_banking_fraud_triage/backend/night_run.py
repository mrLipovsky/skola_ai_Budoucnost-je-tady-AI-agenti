"""The night run - what the CronJob starts every night at 02:00.

Triage every open alert, one run (one thread) per alert. When a run wants to
block a card, it pauses for an analyst: LangGraph saves it in the checkpoint
store, and the loop goes on with the next alert. Nothing waits for a person.
In the morning the analyst answers in the fraud queue (server.py), and each
paused run continues from where it stopped.

    uv run night_run.py     # on the laptop: SQLite (checkpoints.sqlite)

Exit code 0: every alert has an outcome - closed, waiting, or a call.
Exit code 1: an alert failed (the model was down ...). The Job tries again,
and the new try skips the alerts that already have an outcome.
"""

import asyncio
import sys
from collections import Counter
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage

from agent import build_agent
from checkpointer import open_checkpointer
from tools import BANK


def log(text: str) -> None:
    # every step with a time stamp: the audit trail a regulator asks for (kubectl logs)
    print(f"[{datetime.now():%H:%M:%S}] {text}", flush=True)


async def triage(agent, alert_id: str) -> str:
    config = {"configurable": {"thread_id": alert_id}, "recursion_limit": 30}
    if (await agent.aget_state(config)).values:
        return "skipped"  # an earlier run handled it, or it waits for an analyst

    paused = None
    try:
        async for update in agent.astream(
            {"messages": [{"role": "user", "content": f"Triage alert {alert_id}."}]},
            config=config,
            stream_mode="updates",
        ):
            if "__interrupt__" in update:  # saved in the checkpoint store - we do not wait
                paused = update["__interrupt__"][0].value["action_requests"][0]
                continue
            for output in update.values():
                for message in (output or {}).get("messages", []):
                    if isinstance(message, AIMessage):
                        for call in message.tool_calls:
                            log(f"{alert_id} -> {call['name']}({call['args']})")
                    elif isinstance(message, ToolMessage):
                        log(f"{alert_id} <- {message.name}: {message.text[:100]}")
    except Exception as error:
        log(f"{alert_id} FAILED: {type(error).__name__}: {error}")
        await agent.checkpointer.adelete_thread(alert_id)  # so the next try starts it again
        return "failed"

    if paused:
        log(f"{alert_id} WAITS for an analyst: {paused['name']}({paused['args']})")
        return "waits for an analyst"
    report = (await agent.aget_state(config)).values.get("structured_response")
    verdict = report.verdict if report else "no report"
    log(f"{alert_id} DONE: {verdict} - {report.next_step if report else ''}")
    return {"genuine": "closed", "unclear": "needs a call"}.get(verdict, verdict)


async def main() -> int:
    open_alerts = [a for a, alert in BANK["alerts"].items() if alert["status"] == "open"]
    log(f"night run: {len(open_alerts)} open alerts")
    async with open_checkpointer() as checkpointer:
        agent = build_agent(checkpointer)
        outcomes = {alert_id: await triage(agent, alert_id) for alert_id in open_alerts}

    summary = Counter(outcomes.values())
    log("summary: " + ", ".join(f"{n} {outcome}" for outcome, n in summary.items()))
    return 1 if summary["failed"] else 0  # exit code 1 -> the Job counts a failure and tries again


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
