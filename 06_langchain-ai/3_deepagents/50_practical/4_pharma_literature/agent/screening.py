"""The weekly literature check: a lead agent, a case assessor per paper, and a grader.

    the lead           reads the index of the week (/papers/INDEX.md), triages EVERY paper,
                       and sends each paper that can hold a patient case to the assessor
    case-assessor      a sub-agent: one paper, the SOP (a skill), the 4 elements with quotes
    the grader         RubricMiddleware: before the lead may finish, a second agent checks
                       the work against a rubric - and sends it back with what is missing

Code checks after all three (checks.py): every quote word for word in the abstract,
every paper triaged. A safety doctor confirms each case in the UI.
"""

from pathlib import Path
from typing import Literal

from deepagents import FilesystemPermission, GeneralPurposeSubagentProfile, HarnessProfile, RubricMiddleware, create_deep_agent, register_harness_profile
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from langchain.agents.structured_output import ToolStrategy
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pydantic import BaseModel, Field

from model import MODEL_ALIAS, get_model, retry_runaway

HERE = Path(__file__).parent
DRUG = "semaglutide"


# --- the answers ----------------------------------------------------------------

class Element(BaseModel):
    present: bool
    quote: str = Field(default="", description="Words copied EXACTLY from the abstract - empty if the element is missing")


class CaseAssessment(BaseModel):
    pmid: str
    verdict: Literal["valid_case", "no_case"]
    reason: str = Field(description="One sentence: why this is, or is not, a valid case under the SOP")
    patient: Element
    reporter: Element
    suspect_product: Element
    adverse_reaction: Element
    reaction: str = Field(default="", description="The adverse reaction in a few words, for example 'iron deficiency anemia'")
    serious: str = Field(default="not serious", description="Which ICH E2A criterion makes it serious, or 'not serious'")


class Triage(BaseModel):
    pmid: str
    decision: Literal["assessed", "safety_relevant", "not_relevant"] = Field(description=(
        "assessed: it can hold an individual patient on semaglutide - you sent it to the case-assessor. "
        "safety_relevant: a safety topic of semaglutide, but no single patient (a study, a review). "
        "not_relevant: neither."))
    why: str = Field(description="At most 12 words")


class WeeklyReport(BaseModel):
    triage: list[Triage] = Field(description="EVERY paper of the index, once, in the order of the index")
    summary: str = Field(description="2 or 3 sentences for the safety team: how many papers, which cases, what else to read")
    # no list of cases here: code takes them from the case-assessor's answers. In the first
    # run the lead copied all 6 answers into the cases - the 4 "no case" ones too.


# --- the case assessor (one paper per call) ----------------------------------------

ASSESSOR_PROMPT = f"""You assess ONE paper for Sněžka Pharma's drug safety team. Our product is {DRUG}.
Read the skill `case-validity-sop` first, then the paper file you were given. Decide if its abstract
holds a valid case, and fill in all four elements. Copy each quote word for word from the abstract.
Do not write any file."""

assessor = {
    "name": "case-assessor",
    "description": "Assesses ONE paper: is it a valid case for our product under the SOP? Give it the path of the paper, for example /papers/42871539.md.",
    "system_prompt": ASSESSOR_PROMPT,
    "skills": ["/skills/"],
    "middleware": [retry_runaway],
    "response_format": ToolStrategy(CaseAssessment),   # its JSON is the task tool's result
    "permissions": [FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
}


# --- the lead ----------------------------------------------------------------------

LEAD_PROMPT = f"""You run Sněžka Pharma's weekly literature check for {DRUG} (GVP Module VI: at least once a week).
The papers of this week are in /papers/. Start with /papers/INDEX.md: one entry per paper - PMID,
publication types, title, and the start of the abstract.

1. Triage EVERY paper of the index. A paper can hold a case if it describes an individual patient
   who took {DRUG}: a case report, a case series, or a single patient inside another paper. If it can,
   or if you are not sure, it is `assessed`.
2. For each `assessed` paper, call the case-assessor with its path. One paper per call. Several calls
   in one turn are fine.
3. Return the WeeklyReport: every paper in `triage`, and a short summary. Code takes the cases
   from the case-assessor's answers - do not list them yourself."""

# What "done" means - the grader checks the transcript against this (RubricMiddleware).
RUBRIC = f"""1. Every paper that describes an individual patient who took {DRUG} - also a single patient inside a case series or another paper - was sent to the case-assessor.
2. Every assessment with the verdict valid_case is an UNWANTED, harmful effect that the authors link to {DRUG}, in one identifiable patient.
3. No paper was called no_case although its abstract describes such an unwanted effect of {DRUG} in one patient."""

GRADER_PROMPT = """You are the second reader of a weekly drug safety literature check. The transcript
holds the triage of every paper and the case-assessor's answers. Grade them against each criterion of
<rubric>. Read a paper with read_paper when a triage line or an answer looks doubtful - at most 8 papers.
For a failing criterion, the gap names the PMIDs and says what to do. Code checks the quotes and the
counts: you judge only the medicine."""

# No general-purpose sub-agent: the lead has one helper, the case-assessor.
register_harness_profile(
    f"openai:{MODEL_ALIAS}",
    HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)),
)


def for_the_grader(messages: list) -> list:
    """A short, complete view for the grader, not the last 30 raw messages.

    The grader sees each message cut at 4,000 characters. The triage of 60 papers is one
    tool call, longer than that - and in the first run the grader looped and gave no verdict.
    So: the task, the triage as a table, and each assessment on a few lines.
    """
    task = next((m for m in messages if isinstance(m, HumanMessage)), None)
    triage, answers = [], []
    for m in messages:
        if isinstance(m, AIMessage):
            for call in m.tool_calls:
                if call["name"] == "WeeklyReport":
                    triage = call["args"].get("triage", [])
        elif isinstance(m, ToolMessage) and m.name == "task":
            try:
                a = CaseAssessment.model_validate_json(m.content)
            except ValueError:
                continue
            answers.append(f"{a.pmid}: {a.verdict} - {a.reason} | reaction: {a.reaction or '-'} | "
                           f"patient: {a.patient.quote!r} | product: {a.suspect_product.quote!r} | reaction quote: {a.adverse_reaction.quote!r}")
    lines = [f"{t.get('pmid')} {t.get('decision')}: {t.get('why')}" for t in triage]
    chunks = [lines[i:i + 40] for i in range(0, len(lines), 40)] or [["(no triage yet)"]]
    view = [task] if task else []
    view += [AIMessage(content=f"TRIAGE, part {n + 1} of {len(chunks)}:\n" + "\n".join(c)) for n, c in enumerate(chunks)]
    view.append(AIMessage(content="CASE-ASSESSOR ANSWERS:\n" + ("\n".join(answers) or "(none)")))
    return view


def grader_tools(papers: dict[str, dict]) -> list:
    @tool
    def list_papers() -> str:
        """All PMIDs of this week with their titles."""
        return "\n".join(f"{p['pmid']}: {p['title']}" for p in papers.values())

    @tool
    def read_paper(pmid: str) -> str:
        """The title, publication types and abstract of one paper."""
        p = papers.get(pmid.strip())
        return f"{p['title']}\n{', '.join(p['types'])}\n\n{p['abstract']}" if p else f"no paper {pmid} this week"

    return [list_papers, read_paper]


def build_agent(papers_dir: Path, papers: dict[str, dict], on_evaluation=None):
    return create_deep_agent(
        model=get_model(),
        system_prompt=LEAD_PROMPT,
        subagents=[assessor],
        backend=CompositeBackend(
            default=StateBackend(),
            routes={
                "/papers/": FilesystemBackend(root_dir=papers_dir, virtual_mode=True),
                "/skills/": FilesystemBackend(root_dir=HERE / "skills", virtual_mode=True),
            },
        ),
        # the papers and the SOP are read-only - for the lead, and (by its own rule) for the assessor
        permissions=[FilesystemPermission(operations=["write"], paths=["/papers/**", "/skills/**"], mode="deny")],
        response_format=ToolStrategy(WeeklyReport),
        middleware=[
            retry_runaway,
            RubricMiddleware(model=get_model(), system_prompt=GRADER_PROMPT, tools=grader_tools(papers),
                             grader_middleware=[retry_runaway], prepare_messages_for_grader=for_the_grader,
                             max_iterations=3, on_evaluation=on_evaluation),
        ],
        checkpointer=InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=[
            ("screening", "WeeklyReport"), ("screening", "Triage")])),
        name="literature-lead",
    )
