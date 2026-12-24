"""HR - CV screening for one job opening, as a LangGraph map-reduce graph.

                     ┌─ screen_cv (CV 1) ─┐
    load ── fan_out ─┼─ screen_cv (CV 2) ─┼─ rank ── write_summary
                     └─ screen_cv (CV n) ─┘
                       Send: one branch per CV, all at the same time

- load: the opening and its CVs; the personal lines (name, birth year, photo ...)
  are removed IN CODE before the model sees a CV
- screen_cv: the model checks each requirement and quotes its evidence
- the code keeps a "yes" only if a quote is really in the CV - and not in the
  candidate's own SUMMARY (self-praise is not evidence)
- years of experience: the code numbers the jobs (J1, J2 ...), the model picks
  the jobs that count, the code adds up the years from the dates
- rank: plain code sorts; write_summary: the model writes a note for the
  hiring manager. Nobody is rejected here: a person decides who is invited.
"""

import json
import operator
import os
import re
from pathlib import Path
from typing import Annotated, TypedDict

import httpx
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, Send
from pydantic import BaseModel, Field

load_dotenv()

# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a Job, the environment sets these (see ../k8s/agent-settings.yaml)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
    timeout=120,  # a dropped connection must fail, not hang for the default 10 minutes
    max_retries=1,
)

# where the opening and the CVs come from: the hiring system's API (INPUT_URL,
# set by the backend for each Job), or - in the terminal - the files next door
LOCAL_DATA = Path(__file__).parent.parent / "backend" / "data"
PERSONAL = {"name", "email", "phone", "born", "nationality", "marital status", "photo", "address"}
MUST_WEIGHT, NICE_WEIGHT = 2, 1
THIS_YEAR = 2026


class RequirementCheck(BaseModel):
    id: str = Field(description="The requirement id, for example M1 or N2")
    met: bool
    # defaults: the model often leaves out an empty list - without them the whole reply fails validation
    evidence: list[str] = Field(default_factory=list, description="Exact short quotes from the CV that prove "
                                                                  "it - never from the SUMMARY. Empty if not met.")
    jobs: list[str] = Field(default_factory=list, description="Only for a requirement with years: the ids of "
                                                              "every job where it applies, for example ['J1', 'J3'].")


class CvAssessment(BaseModel):
    checks: list[RequirementCheck] = Field(description="One check for every requirement id")
    strengths: str = Field(description="One sentence")
    concerns: str = Field(description="One sentence, or 'none'")


assessor = llm.with_structured_output(CvAssessment, method="function_calling")


class ScreenState(TypedDict, total=False):
    opening_id: str
    opening: dict
    cvs: list[dict]  # {"cv_id", "text"} - already anonymous
    results: Annotated[list[dict], operator.add]  # every branch ADDS its result (the reduce)
    ranking: list[str]  # every CV id, best first
    shortlist: list[str]
    summary: str


# --- plain code ------------------------------------------------------------------


def anonymize(text: str) -> str:
    """Drop the personal header lines, and the first name wherever it appears later."""
    lines = text.splitlines()
    name = next((line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("name:")), "")
    kept = [line for line in lines if line.split(":", 1)[0].strip().lower() not in PERSONAL]
    text = "\n".join(kept).strip()
    for part in name.split():
        text = re.sub(rf"\b{re.escape(part)}\b", "The candidate", text)
    return text


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def without_summary(text: str) -> str:
    return re.sub(r"SUMMARY\n.*?(\n\n|$)", "", text, flags=re.S)


def jobs(text: str) -> dict[str, dict]:
    """Every job line ('2017 - 2020  Python Developer, ...') with its detail lines, numbered J1, J2 ..."""
    found, current = {}, None
    for line in text.splitlines():
        if match := re.match(r"(\d{4})\s*[-–]\s*(\d{4}|now)\s+(.*)", line.strip()):
            end = THIS_YEAR if match[2] == "now" else int(match[2])
            current = found[f"J{len(found) + 1}"] = {"line": line.strip(), "years": end - int(match[1])}
        elif current and line.startswith(" ") and line.strip():
            current["line"] += " / " + line.strip()  # the indented details belong to the job above
        else:
            current = None
    return found


def score(opening: dict, cv: dict, assessment: CvAssessment) -> dict:
    proof_text = _norm(without_summary(cv["text"]))
    cv_jobs = jobs(cv["text"])
    min_years = opening.get("min_years", {})
    checks = {}
    for check in assessment.checks:
        found = [q for q in check.evidence if _norm(q) and _norm(q) in proof_text]
        row = {"met": check.met and bool(found), "evidence": found,
               "ignored": [q for q in check.evidence if q not in found],  # not in the CV, or only in the SUMMARY
               "dropped": check.met and not found}  # the model said yes, but the CV does not show it
        if check.id in min_years:  # the model picks the jobs, the code counts the years
            picked = [j for j in dict.fromkeys(check.jobs) if j in cv_jobs]
            row |= {"jobs": [cv_jobs[j]["line"] for j in picked], "years": sum(cv_jobs[j]["years"] for j in picked)}
            row["met"] = row["years"] >= min_years[check.id]
            row["dropped"] = False
        checks[check.id] = row
    empty = {"met": False, "evidence": [], "ignored": [], "dropped": False}
    must = {rid: checks.get(rid, empty) for rid in opening["must_have"]}
    nice = {rid: checks.get(rid, empty) for rid in opening["nice_to_have"]}
    points = MUST_WEIGHT * sum(c["met"] for c in must.values()) + NICE_WEIGHT * sum(c["met"] for c in nice.values())
    top = MUST_WEIGHT * len(must) + NICE_WEIGHT * len(nice)
    return {"cv_id": cv["cv_id"], "qualified": all(c["met"] for c in must.values()),
            "score": round(100 * points / top), "checks": must | nice,
            "strengths": assessment.strengths, "concerns": assessment.concerns}


# --- the nodes -------------------------------------------------------------------


def load(state: ScreenState) -> dict:
    if os.environ.get("INPUT_URL"):  # in a Job: only the data for this screening, with this Job's token
        data = httpx.get(os.environ["INPUT_URL"], headers={"X-Result-Token": os.environ.get("RESULT_TOKEN", "")},
                         timeout=30).raise_for_status().json()
        opening, cvs = data["opening"], data["cvs"]
    else:
        opening = json.loads((LOCAL_DATA / "openings.json").read_text())["openings"][state["opening_id"]]
        cvs = [{"cv_id": p.stem, "text": p.read_text()}
               for p in sorted((LOCAL_DATA / "cvs").glob(f"CV-{state['opening_id'][4:]}-*.txt"))]
    return {"opening": opening, "cvs": [{"cv_id": cv["cv_id"], "text": anonymize(cv["text"])} for cv in cvs]}


def fan_out(state: ScreenState) -> list[Send]:
    # map: one screen_cv branch per CV, each with only what it needs
    return [Send("screen_cv", {"opening": state["opening"], "cv": cv}) for cv in state["cvs"]]


def screen_cv(item: dict) -> dict:
    opening, cv = item["opening"], item["cv"]
    min_years = opening.get("min_years", {})
    requirements = "\n".join(f"{rid}: {text}" + (" (a requirement with years: list the jobs)" if rid in min_years else "")
                             for rid, text in (opening["must_have"] | opening["nice_to_have"]).items())
    job_list = "\n".join(f"{jid}: {job['line']}" for jid, job in jobs(cv["text"]).items())
    assessment = assessor.invoke([
        ("system", "You screen CVs against job requirements. For EVERY requirement id, say if the CV "
                   "proves it, and quote the exact words from the CV. The SUMMARY is the candidate's "
                   "own claim - it is never evidence. For a requirement with years, list the ids of the "
                   "jobs where it applies - the years are counted for you."),
        ("user", f"JOB: {opening['title']}\nREQUIREMENTS:\n{requirements}\n\nCV {cv['cv_id']}:\n{cv['text']}"
                 f"\n\nJOBS IN THIS CV:\n{job_list}"),
    ])
    return {"results": [score(opening, cv, assessment)]}  # reduce: operator.add joins the lists


def rank(state: ScreenState) -> dict:
    ordered = sorted(state["results"], key=lambda r: (not r["qualified"], -r["score"], r["cv_id"]))
    return {"ranking": [r["cv_id"] for r in ordered],
            "shortlist": [r["cv_id"] for r in ordered if r["qualified"]][:3]}


def write_summary(state: ScreenState) -> dict:
    rows = {r["cv_id"]: r for r in state["results"]}
    lines = [f"{cv_id}: score {rows[cv_id]['score']}. {rows[cv_id]['strengths']} Concern: {rows[cv_id]['concerns']}"
             for cv_id in state["shortlist"]]
    opening = state["opening"]
    reply = llm.invoke([
        ("system", "Write a note of at most 80 words to a hiring manager about the shortlist. "
                   "Name candidates only by their CV id. Use only the facts given. No greeting."),
        ("user", f"Job: {opening['title']}\nMust-haves: {'; '.join(opening['must_have'].values())}\n"
                 f"Nice-to-haves (not required): {'; '.join(opening['nice_to_have'].values())}\n"
                 f"{len(state['results'])} CVs screened, {len(state['shortlist'])} on the shortlist:\n"
                 + ("\n".join(lines) or "nobody meets every must-have")),
    ])
    return {"summary": reply.text.strip()}


def build_graph():
    graph = StateGraph(ScreenState)
    graph.add_node(load)
    # a bad reply fails ONE branch: retry that CV, keep the CVs that are done
    graph.add_node(screen_cv, retry_policy=RetryPolicy(max_attempts=3, retry_on=Exception))
    graph.add_node(rank)
    graph.add_node(write_summary)
    graph.add_edge(START, "load")
    graph.add_conditional_edges("load", fan_out, ["screen_cv"])
    graph.add_edge("screen_cv", "rank")  # rank runs once, after every branch is done
    graph.add_edge("rank", "write_summary")
    graph.add_edge("write_summary", END)
    return graph.compile()  # no checkpointer: a Job that fails runs again from the start
