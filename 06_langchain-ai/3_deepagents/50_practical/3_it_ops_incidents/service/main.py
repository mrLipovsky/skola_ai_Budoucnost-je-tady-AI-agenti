"""One incident in the terminal, against the k3d cluster as it is now.

    ../demo-app/break.sh bad-config     break the app first (or bad-image)
    uv run main.py                      investigate; you approve the rollback here
    uv run main.py --approve            approve without asking (for tests)
    uv run main.py --reject "a note"    reject, with a note the agent learns from
    uv run main.py --forget             start with an empty memory

The memory and the checkpoints are in incidents.sqlite - the same file the
web service (server.py) uses on the laptop. So what one incident taught,
the next one knows, here and in the UI.
"""

import json
import sys
import time
import uuid

import checks
import cluster
import persistence
import runner
from incident import MEMORY_START, RULES_START, IncidentContext, build_agent

T0 = time.time()


def log(text: str) -> None:
    print(f"[{time.time() - T0:6.1f}s] {text}", flush=True)


saver, store = persistence.open_checkpointer_and_store()
if "--forget" in sys.argv:  # an empty memory: no lessons, no team rules
    runner.write_memory(store, MEMORY_START)
    runner.write_rules(store, RULES_START)
runner.ensure_memory(store)
memory_before = runner.read_memory(store)

ctx = IncidentContext(incident_id=f"cli-{uuid.uuid4().hex[:8]}")
facts = checks.snapshot(ctx.namespace, ctx.deployment)
if not facts["unhealthy"]:
    sys.exit("checkout is healthy - break it first: ../demo-app/break.sh bad-config")
reasons = sorted({p["reason"] for p in facts["unhealthy"]})
alert = {"labels": {"alertname": "KubePodNotHealthy", "severity": "warning", "namespace": ctx.namespace, "deployment": ctx.deployment},
         "annotations": {"summary": f"{len(facts['unhealthy'])} pod(s) of {ctx.deployment} are not healthy: {', '.join(reasons)}"}}

agent = build_agent(store, saver)
log(f"incident {ctx.incident_id}: {alert['annotations']['summary']}")
outcome = runner.start(agent, ctx, runner.alert_text(alert), log)
calls = list(outcome.tool_calls)
while outcome.status == "waiting":
    pending = outcome.pending
    print(f"\nThe agent asks to run {pending['tool']}({json.dumps(pending['args'])})")
    print("Code says the rollback changes:", json.dumps(pending["diff"].get("changes"), indent=2))
    if "--reject" in sys.argv:  # --reject "the note": the person says no, and why
        approve, note = False, sys.argv[sys.argv.index("--reject") + 1]
    elif "--approve" in sys.argv:
        approve, note = True, ""
    else:
        approve = input("Approve? [y/n] ").strip().lower() == "y"
        note = "" if approve else input("Why not? (the agent saves this as a rule) ")
    outcome = runner.decide(agent, store, ctx, approve, note, log)
    calls += outcome.tool_calls

if outcome.status != "done":
    sys.exit(f"failed: {outcome.error}")
report = outcome.report
result = checks.check(report, facts, ctx.namespace, ctx.deployment)
memory_after = runner.read_memory(store)

print("\n" + "=" * 78)
print(report["summary"])
print("=" * 78)
for item in report["evidence"]:
    print(f"- {item}")
print(f"\naction: {report['action']} · fix for the team: {report['fix_for_the_team']}")
for name in ("cause_kind", "bad_revision", "good_revision"):
    r = result[name]
    print(f"{name:>14}: agent {r['agent']} · code {r['code']} · {'ok' if r['ok'] else 'WRONG'}")
print(f"   healthy now: {result['healthy_now']}")
print(f"\n{len(calls)} tool calls ({', '.join(calls)}), {time.time() - T0:.0f} s")
print("lessons (AGENTS.md): " + ("changed" if memory_after != memory_before else "unchanged"))
if memory_after != memory_before:
    print(memory_after)
print(runner.read_rules(store))
