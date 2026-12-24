"""Review every file of one data room, then exit - the program in each Kubernetes Job.

    uv run main.py            # DR-1, Pragosoft: 8 contracts in the index, 10 files in the room
    uv run main.py DR-2       # Labe Robotics: 3 contracts

In a Job the backend sets DATAROOM_ID, INPUT_URL (where to get the contracts),
PROGRESS_URL (where to send the plan and each finished review, live),
RESULT_URL and RESULT_TOKEN. In the terminal the contracts come from
../backend/data and the result is only printed.
Exit code 0 = done. Any error = exit code 1 = the Job tries again.
"""

import json
import os
import re
import signal
import sys
import tempfile
import time
from pathlib import Path

import httpx
from langchain_core.messages import AIMessage, ToolMessage

import checks
from review import AmendmentReview, ContractReview, build_agent

# In a container this process is PID 1, and PID 1 IGNORES SIGTERM unless it
# sets a handler. Without this line a deleted pod works on for the 30 s grace
# period - and once it even sent its memo while the Job's new pod started
# again. os._exit, not sys.exit: sys.exit waits for the model calls that the
# reviewers still run in their threads.
signal.signal(signal.SIGTERM, lambda *_: os._exit(143))

START = time.time()
HERE = Path(__file__).parent
dataroom_id = sys.argv[1] if sys.argv[1:] else os.environ.get("DATAROOM_ID", "DR-1")
TOKEN = {"X-Result-Token": os.environ.get("RESULT_TOKEN", "")}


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


# --- 1. the data room on a disk: the agents see it as /dataroom/ ------------

if os.environ.get("INPUT_URL"):
    data = httpx.get(os.environ["INPUT_URL"], headers=TOKEN, timeout=30).raise_for_status().json()
    room, files = data["dataroom"], data["files"]
else:
    source = HERE.parent / "backend" / "data"
    room = json.loads((source / "datarooms.json").read_text())[dataroom_id]
    files = {p.name: p.read_text() for p in sorted((source / "datarooms" / dataroom_id).glob("*.txt"))}

workdir = Path(tempfile.mkdtemp(prefix="dataroom-"))  # an emptyDir in the Job
for name, text in files.items():
    (workdir / name).write_text(text)
deal = f"# The deal\n\n{room['deal']}\n\n{room['buyer_note']}\n\nPlanned closing: {room['closing']}.\n"
(workdir / "DEAL.md").write_text(deal)

# The seller's index names the contracts. The room holds more: an amendment or a side letter
# filed next to its contract. The lead gets only the index - the rest it must learn from the reviews.
index_files = room.get("index") or list(files)
index = "\n".join(f"- /dataroom/{name}" for name in index_files)
log(f"{dataroom_id} {room['target']}: {len(index_files)} contracts in the index, {len(files)} files in {workdir}")

# --- 2. the deep agent, watched step by step --------------------------------

agent = build_agent(workdir)
# deepagents sets recursion_limit 9999 for frontier models. A lost small model
# must fail in minutes, not loop for an hour: about 12 steps per file.
config = {"configurable": {"thread_id": dataroom_id}, "recursion_limit": 40 + 12 * len(files)}
reviews: dict[str, dict] = {}      # contract -> ContractReview
amendments: dict[str, dict] = {}   # amendment or side letter -> AmendmentReview
plan_sizes: list[int] = []         # how many todos, after each write_todos: the plan grows


def updates_of(data: dict):
    for node, update in data.items():
        for item in update if isinstance(update, list) else [update]:  # a node with several Commands sends a list
            if isinstance(item, dict):
                yield node, item


def run(message: str) -> None:
    # version="v2": every part is a dict with type, ns (which agent) and data
    for part in agent.stream({"messages": [{"role": "user", "content": message}]}, config,
                             stream_mode="updates", subgraphs=True, version="v2"):
        lead = part["ns"] == ()
        for node, update in updates_of(part["data"]):
            if lead and update.get("todos"):
                todos = update["todos"]
                done = sum(t["status"] == "completed" for t in todos)
                if plan_sizes and len(todos) > plan_sizes[-1]:
                    log(f"plan: {plan_sizes[-1]} -> {len(todos)} todos, a review found more work")
                plan_sizes.append(len(todos))
                log(f"plan: {done}/{len(todos)} done")
                progress(todos=todos)
            for message in update.get("messages") or []:
                if isinstance(message, AIMessage):
                    for call in message.tool_calls:
                        if lead and call["name"] == "task":
                            log(f"lead -> {call['args'].get('subagent_type')}: {call['args'].get('description')}")
                            path = re.search(r"/dataroom/(\S+)", str(call["args"].get("description")))
                            progress(event=f"delegated: {call['args'].get('description')}",
                                     started=path.group(1).rstrip(".,") if path else None)
                        elif not lead and call["name"] == "read_file":
                            log(f"   reviewer reads {call['args'].get('file_path')}")
                    if not lead and not message.tool_calls:  # a reviewer must end with a ContractReview call
                        log(f"   a reviewer stopped with no answer: finish_reason="
                            f"{message.response_metadata.get('finish_reason')} {str(message.content)[:100]!r}")
                elif lead and isinstance(message, ToolMessage) and message.name == "task":
                    review = parse(message.content)
                    if review is None:
                        log(f"   a task result that is not a review: {str(message.content)[:100]}")
                        continue
                    name = checks.name_of(review["file"])
                    if "base" in review:
                        amendments[name] = review
                        what = f"{len(review['flags'])} new flag(s), removes {review['removes'] or 'nothing'}"
                    else:
                        reviews[name] = review
                        found = [checks.name_of(d["path"]) or d["name"] for d in review["related"]]
                        what = f"{len(review['flags'])} flag(s)" + (f", names {found}" if found else "")
                    log(f"   reviewed {name}: {what}")
                    progress(event=f"reviewed {name}: {what}", file=name)


def parse(content: str) -> dict | None:
    """A task result is an AmendmentReview or a ContractReview. Try the one with more fields first."""
    for schema in (AmendmentReview, ContractReview):
        try:
            return schema.model_validate_json(content).model_dump()
        except ValueError:
            pass
    return None


run(f"Data room {dataroom_id}, target {room['target']}.\n{room['deal']}\n\n"
    f"The index - {len(index_files)} contracts:\n{index}")

# --- 3. code checks that the agent did ALL the work, once -------------------
# Code knows every file of the room. A file with no review gets one more try:
# a contract of the index, an amendment that a review named, or - the worst
# case - an amendment that no reviewer noticed. Code says which contract it
# belongs to, from its number.

named = {checks.name_of(d["path"]) for r in reviews.values() for d in r["related"] if d.get("path")}
todo = []
for name in index_files:
    if name not in reviews:
        todo.append(f"- contract-reviewer: /dataroom/{name}")
for name in files:
    if name not in index_files and name not in amendments:
        base = checks.base_of(name, index_files)
        if name not in named:
            log(f"{name}: no reviewer named it - code found it in the data room")
        todo.append(f"- amendment-reviewer: /dataroom/{name} - it changes /dataroom/{base}")
if todo:
    log(f"{len(todo)} file(s) with no review - the lead gets one more try")
    progress(event=f"files with no review: {len(todo)}")
    run("These files of the data room have no review yet:\n" + "\n".join(todo)
        + "\nDelegate each one to the sub-agent named, now. Then return the Memo again.")

state = agent.get_state(config).values
if state.get("structured_response"):
    memo = state["structured_response"].model_dump()
else:  # the code's table below is still right - send it, and say what is missing
    log("the lead returned no Memo")
    memo = {"summary": "The lead agent returned no memo. The table below is checked by code.",
            "blockers": [], "next_steps": []}
rows = checks.check(reviews, amendments, files, index_files)
needed = checks.consents(rows)
asks = checks.requests(reviews, files)

# --- 4. the result ----------------------------------------------------------

print(f"\n{'=' * 78}\nDUE DILIGENCE MEMO - {room['target']}\n{'=' * 78}\n{memo['summary']}\n")
for title, lines in (("Blockers (the lead agent)", memo["blockers"]), ("Consents before closing (code)", needed),
                     ("Ask the seller for (code)", asks), ("Next steps", memo["next_steps"])):
    print(title + ":\n" + "".join(f"  - {line}\n" for line in lines or ["none"]))
for row in rows:
    amends = f"  amends {row['amends'].split('_')[0]}" if row.get("amends") else ""
    print(f"{row['risk'].upper():>12}  {row['file']}  ({row['counterparty']}){amends}")
    for flag in row["flags"]:
        where = f"clause {flag['clause']}" if flag["verified"] else "QUOTE NOT FOUND - ignored"
        if flag.get("removed_by"):
            where += f" - REMOVED by {flag['removed_by'].split('_')[0]}"
        print(f"{'':14}{flag['risk']:<7}{flag['kind']:<28}{where}")
seconds = round(time.time() - START, 1)
done = len(reviews) + len(amendments)
print(f"\n{done} of {len(files)} files reviewed in {seconds} s"
      + (f" · the plan: {plan_sizes[0]} todos at the start, {max(plan_sizes)} at most" if plan_sizes else " · no plan"))

expected = json.loads((HERE / "expected.json").read_text()).get(dataroom_id)
if expected and not os.environ.get("RESULT_URL"):
    print("\n".join(checks.score(rows, asks, expected)))

# started by the web backend? Then send the result back. A failed POST = exit code 1 = a retry.
if os.environ.get("RESULT_URL"):
    result = {"dataroom_id": dataroom_id, "memo": memo, "consents": needed, "requests": asks, "contracts": rows,
              "todos": state.get("todos", []), "plan_sizes": plan_sizes, "seconds": seconds}
    httpx.post(os.environ["RESULT_URL"], json=result, headers=TOKEN, timeout=30).raise_for_status()
    print(f"sent to {os.environ['RESULT_URL']}")
