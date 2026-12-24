"""One incident run, in steps that can stop and go on later.

    start(...)     the alert goes in; the run ends, or stops at the rollback
    decide(...)    a person's decision goes in; the run goes on from the checkpoint
    go_on(...)     after a crash or a restart: the run goes on from its last checkpoint

Each returns an Outcome: "waiting" (with the rollback the agent asks for),
"done" (with the report), or "failed". The thread id is the incident id,
so any process with the same checkpointer can do the next step.
"""

import time
from dataclasses import dataclass, field

from langgraph.types import Command

import cluster
from incident import MEMORY_FILE, MEMORY_NAMESPACE, MEMORY_START, RULES_FILE, RULES_START, IncidentContext, memory_backend

FINISH = ("Stop the investigation now. Return the incident report with what you have found, "
          "and write in `summary` what is still open.")


@dataclass
class Outcome:
    status: str                           # waiting | done | failed
    pending: dict | None = None           # the rollback call that waits for a person
    report: dict | None = None
    error: str | None = None
    tool_calls: list[str] = field(default_factory=list)


def ensure_memory(store) -> None:
    """The memory file exists from the first incident on - empty, but there."""
    backend = memory_backend(store)
    if backend.read(MEMORY_FILE.removeprefix("/memories")).error:
        backend.write(MEMORY_FILE.removeprefix("/memories"), MEMORY_START)


def write_memory(store, content: str) -> None:
    """A person replaces the file (the UI). The backend writes only new files, so: delete, then write."""
    store.delete(MEMORY_NAMESPACE, MEMORY_FILE.removeprefix("/memories"))
    memory_backend(store).write(MEMORY_FILE.removeprefix("/memories"), content)


def read_rules(store) -> str:
    result = memory_backend(store).read(RULES_FILE.removeprefix("/memories"), limit=500)
    return RULES_START if result.error else (result.file_data or {}).get("content", "")


def write_rules(store, content: str) -> None:
    store.delete(MEMORY_NAMESPACE, RULES_FILE.removeprefix("/memories"))
    memory_backend(store).write(RULES_FILE.removeprefix("/memories"), content)


def add_rule(store, note: str) -> None:
    rule = "- " + " ".join(note.split())
    current = read_rules(store)
    if rule not in current.splitlines():
        write_rules(store, current.replace("(none yet)\n", "").rstrip("\n") + "\n" + rule + "\n")


def read_memory(store) -> str:
    result = memory_backend(store).read(MEMORY_FILE.removeprefix("/memories"), limit=500)
    return "" if result.error else (result.file_data or {}).get("content", "")


def _config(incident_id: str) -> dict:
    return {"configurable": {"thread_id": incident_id}, "recursion_limit": 150}


def _stream(agent, payload, ctx: IncidentContext, log) -> list[str]:
    calls = []
    for part in agent.stream(payload, _config(ctx.incident_id), context=ctx, stream_mode="updates", version="v2"):
        for node, update in (part["data"] or {}).items():
            if node.startswith("HumanInTheLoopMiddleware"):  # it sends the model's message again, after a decision
                continue
            for msg in (update or {}).get("messages", []) if isinstance(update, dict) else []:
                for call in getattr(msg, "tool_calls", None) or []:
                    args = {k: v for k, v in call["args"].items() if k not in ("content", "old_string", "new_string")}
                    calls.append(call["name"])
                    log(f"{call['name']} {args}" if args else call["name"])
    return calls


def _outcome(agent, ctx: IncidentContext, calls: list[str]) -> Outcome:
    state = agent.get_state(_config(ctx.incident_id))
    if state.interrupts:
        request = state.interrupts[0].value["action_requests"][0]
        args = request["args"]
        # what the rollback would change - computed by code, for the person who decides
        diff = cluster.revision_diff(ctx.namespace, ctx.deployment,
                                     cluster.current_revision(ctx.namespace, ctx.deployment), int(args["to_revision"]))
        return Outcome("waiting", pending={"tool": request["name"], "args": args, "diff": diff}, tool_calls=calls)
    report = state.values.get("structured_response")
    if report is None:
        return Outcome("failed", error="the agent returned no report", tool_calls=calls)
    return Outcome("done", report=report.model_dump(), tool_calls=calls)


def _run(agent, payload, ctx: IncidentContext, log) -> Outcome:
    calls = _stream(agent, payload, ctx, log)
    outcome = _outcome(agent, ctx, calls)
    if outcome.status == "failed":  # the tool budget ran out, or a reply looped twice: one short turn more
        log("the turn ended with no report - one more turn: answer now")
        calls += _stream(agent, {"messages": [{"role": "user", "content": FINISH}]}, ctx, log)
        outcome = _outcome(agent, ctx, calls)
    return outcome


def start(agent, ctx: IncidentContext, alert: str, log) -> Outcome:
    return _run(agent, {"messages": [{"role": "user", "content": alert}]}, ctx, log)


def decide(agent, store, ctx: IncidentContext, approve: bool, note: str, log) -> Outcome:
    decision = {"type": "approve"} if approve else {"type": "reject", "message": note or "rejected by the on-call engineer"}
    log(f"the person {'approved' if approve else 'rejected'} the rollback" + (f": {note}" if note else ""))
    if note and not approve:  # the note becomes a team rule - code writes it, not the model
        add_rule(store, note)
        log("code: the note is now a team rule (RULES.md)")
    return _run(agent, Command(resume={"decisions": [decision]}), ctx, log)


def go_on(agent, ctx: IncidentContext, log) -> Outcome:
    """None as the input = no new message: LangGraph runs on from the last checkpoint."""
    if agent.get_state(_config(ctx.incident_id)).interrupts:
        return _outcome(agent, ctx, [])
    log("going on from the last checkpoint")
    return _run(agent, None, ctx, log)


def alert_text(alert: dict) -> str:
    labels, notes = alert.get("labels", {}), alert.get("annotations", {})
    return (f"ALERT {labels.get('alertname', 'unknown')} ({labels.get('severity', 'warning')}) since "
            f"{alert.get('startsAt', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))}\n"
            f"namespace {labels.get('namespace')}, deployment {labels.get('deployment')}\n"
            f"{notes.get('summary', '')}\n{notes.get('description', '')}").strip()
