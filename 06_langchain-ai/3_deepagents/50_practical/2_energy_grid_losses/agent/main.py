"""Answer one question about grid losses, then exit - the program in each Kubernetes Job.

    uv run main.py                                   # the October question about D4
    uv run main.py "Did the cold week in October raise the losses in every district?"

In a Job the backend sets QUESTION, INPUT_URL (where to get the data),
PROGRESS_URL, RESULT_URL and RESULT_TOKEN. In the terminal the data comes
from ../backend/data and the result is only printed.

The model's code never runs here. This process starts a sandbox
(sandbox.py), copies the data into it, and gives the agent `execute` there.
Exit code 0 = done. Any error = exit code 1 = the Job tries again.
"""

import base64
import json
import os
import signal
import sys
import time
from pathlib import Path

import httpx
from langchain_core.messages import AIMessage, ToolMessage

import checks
from analyst import DATA_README, build_agent
from sandbox import open_sandbox

DEFAULT_QUESTION = "Why were the losses in district D4 higher in October 2026 than in the months before?"
START = time.time()
HERE = Path(__file__).parent
question = sys.argv[1] if sys.argv[1:] else os.environ.get("QUESTION", DEFAULT_QUESTION)
TOKEN = {"X-Result-Token": os.environ.get("RESULT_TOKEN", "")}
sandbox = None


def stop(*_) -> None:
    """PID 1 ignores SIGTERM without a handler (example 1). Remove the box, then go."""
    if sandbox is not None:
        sandbox.close()
    os._exit(143)


signal.signal(signal.SIGTERM, stop)


def log(text: str) -> None:
    print(f"[{time.time() - START:6.1f}s] {text}", flush=True)


def progress(**body) -> None:
    """Tell the backend what the agent does now. A lost update is not worth a failed Job."""
    if os.environ.get("PROGRESS_URL"):
        try:
            httpx.post(os.environ["PROGRESS_URL"], json={"seconds": round(time.time() - START, 1), **body},
                       headers=TOKEN, timeout=10)
        except httpx.HTTPError as error:
            log(f"progress not sent: {error}")


# --- 1. the data --------------------------------------------------------------

if os.environ.get("INPUT_URL"):
    data = httpx.get(os.environ["INPUT_URL"], headers=TOKEN, timeout=60).raise_for_status().json()
    files = {name: base64.b64decode(text) for name, text in data["files"].items()}
else:
    files = {p.name: p.read_bytes() for p in sorted((HERE.parent / "backend" / "data").glob("*.csv"))}

# --- 2. the sandbox, with the data inside --------------------------------------

sandbox = open_sandbox()
log(f"sandbox {sandbox.id} started")
progress(event=f"sandbox {sandbox.id} started")
try:
    uploads = [(f"/workspace/data/{name}", content) for name, content in files.items()]
    uploads.append(("/workspace/data/README.md", DATA_README.encode()))
    failed = [u.path for u in sandbox.upload_files(uploads) if u.error]
    if failed:
        raise RuntimeError(f"upload failed: {failed}")
    log(f"{len(uploads)} files in /workspace/data/ ({sum(len(c) for _, c in uploads) // 1024} KB)")

    # --- 3. the agent, watched step by step --------------------------------------

    agent = build_agent(sandbox)
    # deepagents sets 9999. A step is a graph node, and one round of the agent is 5 nodes
    # (model, 3 middleware hooks, tools). The tool budgets in analyst.py end a run after
    # at most 50 tool rounds - 300 steps is only the last safety net.
    config = {"configurable": {"thread_id": "analysis"}, "recursion_limit": 300}
    final: dict = {}

    FINISH = ("Stop the investigation now: no more scripts. Return the Analysis with what you have found "
              "so far, and write in `answer` what is still open.")

    def run(message: str, finish: bool = True) -> dict:
        """One turn of the agent. Returns its Analysis as a dict.

        A turn can end with no Analysis: the tool budget ran out (analyst.py), or a
        reply looped twice (model.py). Then the agent gets one more short turn that
        asks only for the Analysis.
        """
        global final
        for part in agent.stream({"messages": [{"role": "user", "content": message}]}, config,
                                 stream_mode=["updates", "values"], version="v2"):
            if part["type"] == "values":
                final = part["data"]
                continue
            for node, update in part["data"].items():
                for item in update if isinstance(update, list) else [update]:
                    if not isinstance(item, dict):
                        continue
                    if item.get("todos"):
                        todos = item["todos"]
                        log("plan: " + " | ".join(f"[{t['status'][0]}] {t['content'][:40]}" for t in todos))
                        progress(todos=todos)
                    for msg in item.get("messages") or []:
                        if isinstance(msg, AIMessage):
                            for call in msg.tool_calls:
                                args = call["args"]
                                if call["name"] == "execute":
                                    log(f"$ {args.get('command')}")
                                    progress(event=f"$ {args.get('command')}")
                                elif call["name"] in ("write_file", "edit_file"):
                                    log(f"{call['name']} {args.get('file_path')}")
                                    progress(event=f"{call['name']} {args.get('file_path')}")
                        elif isinstance(msg, ToolMessage) and msg.name == "execute":
                            first = str(msg.content).strip().splitlines()[:1]
                            log(f"  -> {first[0][:120] if first else '(no output)'}")
        if not final.get("structured_response") and finish:
            log("the turn ended with no Analysis - one more turn: answer now")
            progress(event="the turn ended with no Analysis - asked for the answer now")
            return run(FINISH, finish=False)
        if not final.get("structured_response"):
            for msg in final.get("messages", [])[-4:]:  # the Job's log says why
                calls = [c["name"] for c in getattr(msg, "tool_calls", None) or []]
                log(f"  last: {type(msg).__name__} {calls or ''} {str(msg.content)[:300]!r} "
                    f"{getattr(msg, 'response_metadata', {}).get('finish_reason', '')}")
            raise RuntimeError("the agent returned no Analysis")  # exit 1: the Job tries once more
        return final["structured_response"].model_dump()

    analysis = run(question)

    # --- 4. code checks every number, and sends the agent back once ----------------

    result_checks = checks.check(analysis, files)
    log(f"code checks: {len(result_checks['problems'])} problem(s)" + "".join(f"\n    - {p}" for p in result_checks["problems"]))
    if result_checks["problems"]:
        progress(event=f"code found {len(result_checks['problems'])} problem(s) - back to the agent")
        second = run("Code checked your Analysis against the data and found these problems:\n"
                     + "\n".join(f"- {p}" for p in result_checks["problems"])
                     + "\nFix them with new scripts, then return the whole Analysis again. "
                     "Keep every cause that code did not complain about.")
        second_checks = checks.check(second, files)
        log(f"after the second turn: {len(second_checks['problems'])} problem(s)")
        # a second try can be worse than the first - code keeps the one with fewer problems
        if len(second_checks["problems"]) <= len(result_checks["problems"]):
            analysis, result_checks = second, second_checks
        else:
            log("the first Analysis had fewer problems - it stays")
    balance = result_checks["balance"]

    # --- 5. code checks the numbers; the charts and scripts come out of the box ----

    listing, _ = sandbox._run("ls /workspace/*.py /workspace/charts/*.png 2>/dev/null", None, 30)
    paths = sorted(set(listing.split()) | set(analysis["charts"]))
    out = {d.path: d.content for d in sandbox.download_files(paths) if d.content is not None}
finally:
    sandbox.close()
    log(f"sandbox {sandbox.id} deleted")

charts = {p: "data:image/png;base64," + base64.b64encode(c).decode() for p, c in out.items() if p.endswith(".png")}
scripts = {p: c.decode(errors="replace") for p, c in out.items() if p.endswith(".py")}

# --- 6. the result --------------------------------------------------------------

print(f"\n{'=' * 78}\n{question}\n{'=' * 78}\n{analysis['answer']}\n")
for name in ("loss_pct", "baseline_loss_pct"):
    c = result_checks[name]
    print(f"{name:>18}: agent {c['agent']} · code {c['code']} · {'ok' if c['ok'] else 'WRONG'}")
for cause in result_checks["causes"]:
    print(f"\n- {cause['kind']}: {cause['what']}")
    for meter, verdict in cause["verdicts"].items():
        print(f"    {meter}: {verdict}")
seconds = round(time.time() - START, 1)
print(f"\nthe causes explain {balance['explained_kwh']} of {balance['extra_kwh']} kWh extra loss ({balance['share']:.0%})")
print(f"{len(scripts)} scripts, {len(charts)} charts, {seconds} s")

if question == DEFAULT_QUESTION and not os.environ.get("RESULT_URL"):
    found, total, missed = checks.score(analysis, json.loads((HERE / "expected.json").read_text()))
    print(f"planted causes found: {found} of {total}" + (f" - missed: {'; '.join(missed)}" if missed else ""))

# started by the web backend? Then send the result back. A failed POST = exit code 1 = a retry.
if os.environ.get("RESULT_URL"):
    result = {"question": question, "analysis": analysis, "checks": result_checks, "balance": balance, "charts": charts,
              "scripts": scripts, "todos": final.get("todos", []), "seconds": seconds}
    httpx.post(os.environ["RESULT_URL"], json=result, headers=TOKEN, timeout=60).raise_for_status()
    print(f"sent to {os.environ['RESULT_URL']}")
