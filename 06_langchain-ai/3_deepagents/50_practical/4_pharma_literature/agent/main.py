"""Check one week of literature for safety cases, then exit - the program in each CronJob run.

    uv run main.py                          # the test week, 2026-10-12 to 2026-10-18 (60 papers)
    uv run main.py 2026-10-19 2026-10-25    # any week, start and end day
    uv run main.py last                     # the last full week, Monday to Sunday

In the cluster the backend sets WEEK (the Monday), RESULT_URL, PROGRESS_URL and
RESULT_TOKEN - for the weekly CronJob and for the button alike. The papers come
from PubMed, also in the cluster.
Exit code 0 = done. Any error = exit code 1 = the Job tries again.
"""

import json
import os
import signal
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from langchain_core.messages import AIMessage, ToolMessage

import checks
import pubmed
from screening import DRUG, RUBRIC, CaseAssessment, build_agent

# PID 1 in a container ignores SIGTERM without a handler (example 1). os._exit:
# the assessors may still run model calls in their threads.
signal.signal(signal.SIGTERM, lambda *_: os._exit(143))

START = time.time()
HERE = Path(__file__).parent
TOKEN = {"X-Result-Token": os.environ.get("RESULT_TOKEN", "")}


def log(text: str) -> None:
    print(f"[{time.time() - START:6.1f}s] {text}", flush=True)


def progress(**body) -> None:
    """Tell the backend what the agents do now. A lost update is not worth a failed run."""
    if os.environ.get("PROGRESS_URL"):
        try:
            httpx.post(os.environ["PROGRESS_URL"], json={"seconds": round(time.time() - START, 1), **body},
                       headers=TOKEN, timeout=10)
        except httpx.HTTPError as error:
            log(f"progress not sent: {error}")


def the_week(args: list[str]) -> tuple[str, str]:
    choice = args[0] if args else os.environ.get("WEEK", "2026-10-12")
    if choice == "last":
        monday = date.today() - timedelta(days=date.today().weekday() + 7)
        return monday.isoformat(), (monday + timedelta(days=6)).isoformat()
    end = args[1] if len(args) > 1 else (date.fromisoformat(choice) + timedelta(days=6)).isoformat()
    return choice, end


# --- 1. the week's papers, as files: the agents see them as /papers/ ------------------

start, end = the_week(sys.argv[1:])
papers = {p["pmid"]: p for p in pubmed.week(DRUG, start, end)}
workdir = Path(tempfile.mkdtemp(prefix="papers-"))  # an emptyDir in the Job
index = [f"# PubMed, {DRUG}, entered {start} to {end}: {len(papers)} papers\n"]
for p in papers.values():
    (workdir / f"{p['pmid']}.md").write_text(
        f"# {p['title']}\n\nPMID {p['pmid']} · {p['journal']} {p['year']} · {', '.join(p['types'])}\n\n{p['abstract'] or '(no abstract)'}\n")
    index.append(f"- {p['pmid']} [{', '.join(t for t in p['types'] if t != 'Journal Article') or 'article'}] "
                 f"{p['title']} | {p['abstract'][:220].replace(chr(10), ' ')}")
(workdir / "INDEX.md").write_text("\n".join(index) + "\n")
log(f"{len(papers)} papers for {DRUG}, {start} to {end}")
progress(event=f"{len(papers)} papers from PubMed, {start} to {end}")

# --- 2. the agents, watched step by step -------------------------------------------

evaluations: list[dict] = []


def graded(evaluation) -> None:
    """RubricMiddleware calls this after each grading: the grader's verdict and its gaps."""
    gaps = [f"{c['name'][:60]}: {c['gap']}" for c in evaluation.get("criteria", []) if not c.get("passed")]
    evaluations.append({"result": evaluation["result"], "explanation": evaluation.get("explanation", ""), "gaps": gaps})
    log(f"GRADER {evaluation['result']}: {evaluation.get('explanation', '')[:160]}")
    for gap in gaps:
        log(f"   gap - {gap[:200]}")
    progress(event=f"grader: {evaluation['result']}", grader=evaluations)


agent = build_agent(workdir, papers, on_evaluation=graded)
config = {"configurable": {"thread_id": f"{start}"}, "recursion_limit": 600}
assessments: dict[str, dict] = {}


def run(message: str) -> None:
    payload = {"messages": [{"role": "user", "content": message}], "rubric": RUBRIC}
    for part in agent.stream(payload, config, stream_mode="updates", subgraphs=True, version="v2"):
        lead = part["ns"] == ()
        for update in part["data"].values():
            for item in update if isinstance(update, list) else [update]:
                for msg in (item or {}).get("messages", []) if isinstance(item, dict) else []:
                    if lead and isinstance(msg, AIMessage):
                        for call in msg.tool_calls:
                            if call["name"] == "task":
                                log(f"lead -> case-assessor: {call['args'].get('description', '')[:90]}")
                    elif lead and isinstance(msg, ToolMessage) and msg.name == "task":
                        try:
                            a = CaseAssessment.model_validate_json(msg.content).model_dump()
                        except ValueError:
                            log(f"   a task result that is not an assessment: {str(msg.content)[:100]}")
                            continue
                        assessments[a["pmid"].strip()] = a
                        log(f"   assessed {a['pmid']}: {a['verdict']} - {a['reason'][:100]}")
                        progress(event=f"assessed {a['pmid']}: {a['verdict']}", assessment=a)


run(f"This week's papers are in /papers/ - start with /papers/INDEX.md ({len(papers)} papers).")

state = agent.get_state(config).values
report = state["structured_response"].model_dump() if state.get("structured_response") else None
if report is None:
    log("the lead returned no report - one more turn")
    run("Return the WeeklyReport now, with what you have.")
    state = agent.get_state(config).values
    report = state["structured_response"].model_dump() if state.get("structured_response") else None
if report is None:
    sys.exit("the lead returned no report")  # exit 1: the Job tries again

# the grader failed (its reply looped - about 1 run in 2 with the 26B)? RubricMiddleware gives up
# then. A new turn with the same rubric is a new grading run: one more try, once.
if evaluations and evaluations[-1]["result"] == "grader_error":
    log("the grader gave no verdict - one more grading round")
    progress(event="the grader gave no verdict - one more round")
    run("The second reader could not grade your report. Return the same WeeklyReport again, unchanged.")
    state = agent.get_state(config).values
    report = state["structured_response"].model_dump() if state.get("structured_response") else report

# code checks that the lead did ALL the work, once: an `assessed` paper needs an assessment
not_sent = [t["pmid"].strip() for t in report["triage"] if t["decision"] == "assessed" and t["pmid"].strip() not in assessments]
if not_sent:
    log(f"triaged 'assessed' but never sent: {', '.join(not_sent)} - the lead gets one more try")
    progress(event=f"not sent to the assessor: {', '.join(not_sent)}")
    run("You triaged these papers `assessed`, but the case-assessor never got them:\n"
        + "\n".join(f"- /papers/{pmid}.md" for pmid in not_sent)
        + "\nCall the case-assessor for each one now, then return the WeeklyReport again.")
    state = agent.get_state(config).values
    report = state["structured_response"].model_dump() if state.get("structured_response") else report

# --- 3. code checks the facts -------------------------------------------------------

result_checks = checks.check(report, assessments, papers, DRUG)
cases = [a for a in assessments.values() if a["verdict"] == "valid_case"]
report["cases"] = cases  # for the backend and the UI: the assessor's answers, taken by code

seconds = round(time.time() - START, 1)
print(f"\n{'=' * 78}\nLITERATURE CHECK - {DRUG}, {start} to {end}\n{'=' * 78}\n{report['summary']}\n")
counts = {d: sum(t["decision"] == d for t in report["triage"]) for d in ("assessed", "safety_relevant", "not_relevant")}
print(f"triage of {result_checks['triaged']}/{len(papers)} papers: {counts}")
for case, verdict in zip(cases, result_checks["cases"]):
    print(f"\nCASE {case['pmid']}: {case['reaction']} ({case['serious']})  {'ok' if verdict['ok'] else 'PROBLEM'}")
    for name in checks.ELEMENTS:
        print(f"   {name:<17} {verdict['elements'][name]:<10} {case[name]['quote'][:90]!r}")
print(f"\ngrader: {' -> '.join(e['result'] for e in evaluations) or 'did not run'}")
for problem in result_checks["problems"]:
    print(f"code: {problem}")
print(f"{len(assessments)} papers assessed, {seconds} s")

expected = json.loads((HERE / "expected.json").read_text())
if start == "2026-10-12" and not os.environ.get("RESULT_URL"):
    s = checks.score(assessments, expected)
    print(f"cases a person found: {len(s['found'])} of {len(expected['cases'])}"
          + (f" - missed {', '.join(s['missed'])}" if s["missed"] else "") + (f" - extra {', '.join(s['extra'])}" if s["extra"] else ""))

if os.environ.get("RESULT_URL"):
    result = {"week": [start, end], "drug": DRUG, "report": report, "checks": result_checks, "grader": evaluations,
              "assessments": list(assessments.values()), "titles": {p: papers[p]["title"] for p in papers}, "seconds": seconds}
    httpx.post(os.environ["RESULT_URL"], json=result, headers=TOKEN, timeout=30).raise_for_status()
    print(f"sent to {os.environ['RESULT_URL']}")
