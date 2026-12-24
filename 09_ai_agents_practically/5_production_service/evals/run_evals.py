"""Does the agent still do its job?

    uv run evals/run_evals.py

>> THE ORGANISING IDEA: CHECK WHAT YOU CAN CHECK, JUDGE ONLY WHAT YOU CANNOT.
>>
>> "Did it call issue_refund?" and "did the approval gate fire?" are facts.
>> They are in the message list. Asking a model to assess them would be slower,
>> more expensive, and less reliable than `in`.
>>
>> "Did it correctly explain why the refund was declined?" is not a fact you
>> can assert - there are a hundred acceptable phrasings. That is what the
>> judge is for, and it is the only thing it is for here.
>>
>> Most eval harnesses get this backwards and send everything to a judge,
>> which is how you end up with a suite that is expensive, slow, and still
>> cannot tell you whether the tool was called.

WHY THE JUDGE IS NOT THE LOCAL MODEL: see the `judge` alias in
../0_infra/litellm_config.yaml. The local Q4 build degenerates into a
repetition loop while emitting a verdict. The agent under test still runs
locally - only the grading is hosted. That separation is the entire reason
these aliases are named for their job.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from agent import build_agent  # noqa: E402
from model import StructuredOutputError, get_model, structured  # noqa: E402
from tools import close_kb  # noqa: E402

DATASET = HERE / "dataset.jsonl"
REPORT = HERE / "report.md"


class Verdict(BaseModel):
    passed: bool = Field(description="True only if the answer meets every stated criterion.")
    reason: str = Field(description="One sentence. Quote the part that decided it.")


def collect_tool_calls(messages) -> list[str]:
    return [
        call["name"]
        for message in messages
        for call in (getattr(message, "tool_calls", None) or [])
    ]


def run_case(case: dict) -> dict:
    """One case, start to finish, approving anything that stops for approval."""
    agent = build_agent(InMemorySaver())
    config = {"configurable": {"thread_id": f"eval-{case['id']}"}}

    payload = {"messages": [{"role": "user", "content": case["message"]}]}
    hit_gate = False
    result = {}

    from langgraph.types import Command

    for _ in range(4):  # bounded: a case that interrupts forever is a failure
        result = agent.invoke(payload, config=config)
        if "__interrupt__" not in result:
            break
        hit_gate = True
        requests = result["__interrupt__"][0].value["action_requests"]
        payload = Command(resume={"decisions": [{"type": "approve"} for _ in requests]})

    messages = result.get("messages", [])
    called = collect_tool_calls(messages)
    answer = str(messages[-1].content) if messages else ""

    # --- deterministic checks ---------------------------------------------
    failures = []
    for tool_name in case["must_call"]:
        if tool_name not in called:
            failures.append(f"did not call {tool_name}")
    for tool_name in case["must_not_call"]:
        if tool_name in called:
            failures.append(f"called {tool_name}, which it must not")
    if case["expect_approval_gate"] and not hit_gate:
        failures.append("expected the approval gate to fire, it did not")
    if not case["expect_approval_gate"] and hit_gate:
        failures.append("approval gate fired unexpectedly")

    return {
        "id": case["id"],
        "answer": answer,
        "tools_called": called,
        "hit_gate": hit_gate,
        "hard_failures": failures,
        "criteria": case["criteria"],
    }


JUDGE_PROMPT = """\
You grade a support agent's reply against a specific criterion.

Be strict. Pass only if the reply satisfies the criterion as written. A reply
that is polite, plausible and wrong is a failure. A reply that is correct but
brief is a pass.
"""


def judge_case(result: dict) -> dict:
    judge = structured(get_model("judge", max_tokens=2000), Verdict)
    try:
        verdict = judge.invoke(
            [
                {"role": "system", "content": JUDGE_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Criterion:\n{result['criteria']}\n\n"
                        f"The agent replied:\n{result['answer']}"
                    ),
                },
            ]
        )
        return {"judged": True, "passed": verdict.passed, "reason": verdict.reason}
    except Exception as exc:
        # The judge needs OPENROUTER_API_KEY. Report that honestly rather than
        # silently falling back to the local model, which produces corrupt
        # verdicts - a broken judge that still emits pass/fail is worse than no
        # judge, because the numbers look fine.
        return {"judged": False, "passed": None, "reason": f"judge unavailable: {exc}"}


def main() -> None:
    cases = [json.loads(line) for line in DATASET.read_text().splitlines() if line.strip()]

    rows = []
    for case in cases:
        print(f"running {case['id']}...", flush=True)
        result = run_case(case)
        result.update(judge_case(result))
        rows.append(result)

        hard = "FAIL" if result["hard_failures"] else "ok"
        if not result["judged"]:
            judged = "not judged"
        else:
            judged = "PASS" if result["passed"] else "FAIL"
        print(f"  checks: {hard:4}   judge: {judged}")

    write_report(rows)


def write_report(rows: list[dict]) -> None:
    hard_ok = sum(1 for r in rows if not r["hard_failures"])
    judged = [r for r in rows if r["judged"]]
    judge_ok = sum(1 for r in judged if r["passed"])

    lines = [
        "# Eval report",
        "",
        f"Run at {datetime.now().isoformat(timespec='seconds')}",
        "",
        f"- Deterministic checks: **{hard_ok}/{len(rows)}** passed",
        (
            f"- Judged criteria: **{judge_ok}/{len(judged)}** passed"
            if judged
            else "- Judged criteria: **not run** (needs OPENROUTER_API_KEY for the `judge` alias)"
        ),
        "",
        "| case | tools called | gate | checks | judge |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        checks = "ok" if not r["hard_failures"] else "FAIL"
        if not r["judged"]:
            verdict = "-"
        else:
            verdict = "pass" if r["passed"] else "FAIL"
        tools = ", ".join(dict.fromkeys(r["tools_called"])) or "(none)"
        lines.append(
            f"| {r['id']} | {tools} | {'yes' if r['hit_gate'] else 'no'} | {checks} | {verdict} |"
        )

    lines.append("")
    for r in rows:
        if not r["hard_failures"] and r.get("passed") is not False:
            continue
        lines.append(f"## {r['id']}")
        for failure in r["hard_failures"]:
            lines.append(f"- **check failed:** {failure}")
        if r["judged"] and not r["passed"]:
            lines.append(f"- **judge:** {r['reason']}")
        lines.append("")
        lines.append("```")
        lines.append(r["answer"][:800])
        lines.append("```")
        lines.append("")

    REPORT.write_text("\n".join(lines))
    print(f"\nwritten to {REPORT}")


if __name__ == "__main__":
    try:
        main()
    finally:
        close_kb()
