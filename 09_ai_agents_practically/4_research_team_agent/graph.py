"""A research team that produces a brief.

                                    ┌────────────┐
    START ─▶ plan ──────Send───────▶│ researcher │ ×N, in parallel
                 ▲                  └────────────┘
                 │                        │
                 │                        ▼
                 │                   ┌────────┐
                 └─── gaps found ────│ critic │
                     (max 2 rounds)  └────────┘
                                          │ satisfied / out of rounds
                                          ▼
                                     ┌────────┐
                                     │ writer │──▶ output/brief.md ──▶ END
                                     └────────┘

>> WHY THE ROUTING IS DETERMINISTIC AND NOT AN LLM SUPERVISOR.
>>
>> The textbook multi-agent pattern is a supervisor that reads the state and
>> decides who works next. It is genuinely the right answer when the next step
>> is unpredictable. This is not that situation: the sequence here is
>> plan, research, check, write, always, and the only real decision is "is
>> there a gap worth another round" - one boolean.
>>
>> Handing that to a model buys nothing and costs the most valuable thing in
>> the system. A supervisor is a single point of failure that fails SILENTLY:
>> when it routes wrongly nothing errors, you just get a brief with a section
>> missing, and you find out by reading it. On a local model it is also the
>> least reliable component in the design.
>>
>> So the control flow is `if` statements, and the model is used for the parts
>> only a model can do - deciding what to ask, judging what is missing, and
>> writing prose. The course's earlier `2_langgraph/6_agents/3_supervision`
>> shows the LLM-routed version; this is the argument for not reaching for it
>> by default.
>>
>> THE ONE THING THAT GENUINELY NEEDS SUB-AGENTS IS CONTEXT.
>> Each researcher runs its own agent loop with its own message list. Six
>> searches at five results each is a lot of text, and it stays inside that
>> loop - the coordinator only ever sees the condensed findings. That is not
>> tidiness, it is the difference between a research run that fits in the
>> window and one that dies halfway through.
"""

import operator
from pathlib import Path
from typing import Annotated, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from model import StructuredOutputError, get_model, structured
from tools import web_search

HERE = Path(__file__).parent
OUTPUT = HERE / "output"

MAX_ROUNDS = 2
SUBQUESTIONS = 3


class ResearchPlan(BaseModel):
    subquestions: list[str] = Field(
        description=(
            f"Exactly {SUBQUESTIONS} specific, separately-searchable questions that "
            f"together answer the brief. Each must stand alone."
        )
    )


class Critique(BaseModel):
    satisfied: bool = Field(description="True if the findings answer the brief well enough.")
    gaps: list[str] = Field(
        default_factory=list,
        description="Up to 2 specific questions still unanswered. Empty if satisfied.",
    )


class Finding(TypedDict):
    question: str
    summary: str


class TeamState(TypedDict, total=False):
    topic: str
    plan: list[str]
    findings: Annotated[list[Finding], operator.add]
    rounds: int
    gaps: list[str]
    brief: str


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


def plan_node(state: TeamState) -> dict:
    plan = structured(get_model("agent", max_tokens=6000), ResearchPlan).invoke(
        [
            {
                "role": "system",
                "content": (
                    "You plan research. Break the brief into exactly "
                    f"{SUBQUESTIONS} specific questions that can each be researched "
                    "independently on the web. Do not answer them."
                ),
            },
            {"role": "user", "content": state["topic"]},
        ]
    )
    return {"plan": plan.subquestions[:SUBQUESTIONS], "rounds": 1, "findings": []}


def fan_out_research(state: TeamState):
    questions = state.get("gaps") or state["plan"]
    return [Send("researcher", {"question": q, "topic": state["topic"]}) for q in questions]


# ---------------------------------------------------------------------------
# Researcher - one per question, own context
# ---------------------------------------------------------------------------

RESEARCHER_PROMPT = """\
You research ONE question using web_search, then report what you found.

- Run 2 or 3 searches. Different wordings find different sources.
- Then STOP searching and write your answer.
- Answer as 3-5 bullet points. Every bullet must end with its source URL.
- If the searches did not answer the question, say so plainly. Do not fill the
  gap from memory - a confident guess is worse than a gap here, because the
  next agent cannot tell the difference.

Your reply is read by another agent, not by a person. No preamble, no sign-off.
"""


def researcher_node(state: dict) -> dict:
    """One question, one isolated agent loop.

    ModelCallLimitMiddleware is the budget. Without it a model that likes
    searching will search, and the failure mode is not an error - it is a
    research run that takes twenty minutes and returns the same three URLs.
    """
    agent = create_agent(
        model=get_model("agent", max_tokens=6000),
        tools=[web_search],
        system_prompt=RESEARCHER_PROMPT,
        middleware=[ModelCallLimitMiddleware(run_limit=6, exit_behavior="end")],
    )

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": state["question"]}]},
            config={"recursion_limit": 30},
        )
        summary = str(result["messages"][-1].content).strip()
    except Exception as exc:
        # One dead researcher must not take the brief with it. The gap is
        # recorded as a finding so the critic can see it and ask again.
        summary = f"(research failed: {type(exc).__name__}: {exc})"

    return {"findings": [{"question": state["question"], "summary": summary}]}


# ---------------------------------------------------------------------------
# Critic
# ---------------------------------------------------------------------------


def critic_node(state: TeamState) -> dict:
    """Does what we have actually answer the brief?

    >> THE CHEAPEST QUALITY STEP IN THIS CHAPTER. One extra model call that
    >> reads the findings against the original request and names what is
    >> missing. It is worth having because the failure mode of a research
    >> pipeline is not a wrong answer, it is a CONFIDENT INCOMPLETE one - and
    >> nothing else in the design is looking for absence.
    """
    digest = "\n\n".join(
        f"Q: {f['question']}\n{f['summary']}" for f in state["findings"]
    )

    try:
        critique = structured(get_model("agent", max_tokens=6000), Critique).invoke(
            [
                {
                    "role": "system",
                    "content": (
                        "You review research for COMPLETENESS, not style. Given the "
                        "brief and the findings so far, decide whether the brief can "
                        "be answered. If not, name at most 2 specific missing "
                        "questions. Be strict about findings that say they failed."
                    ),
                },
                {"role": "user", "content": f"Brief: {state['topic']}\n\nFindings:\n{digest}"},
            ]
        )
    except StructuredOutputError:
        # If the critic itself fails, proceed rather than stall. A missing
        # quality check is a worse brief; a crash is no brief at all.
        return {"gaps": [], "rounds": state.get("rounds", 1) + 1}

    gaps = [] if critique.satisfied else critique.gaps[:2]
    return {"gaps": gaps, "rounds": state.get("rounds", 1) + 1}


def route_after_critic(state: TeamState) -> Literal["researcher", "writer"]:
    if state.get("gaps") and state.get("rounds", 1) <= MAX_ROUNDS:
        return "researcher"
    return "writer"


# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------

WRITER_PROMPT = """\
You write a short competitive-intelligence brief in Markdown.

Structure:
  # <title>
  **Bottom line:** one paragraph a busy reader could stop after.
  ## <one section per research question>
  ## Sources        - every URL used, one per line

Rules:
- Use ONLY the findings given. Do not add anything from your own knowledge.
- If a finding says the research failed, say so in the brief under a
  "Gaps" heading. Do not paper over it.
- Keep it under 600 words.
"""


def writer_node(state: TeamState) -> dict:
    digest = "\n\n".join(
        f"### {f['question']}\n{f['summary']}" for f in state["findings"]
    )
    response = get_model("chat", max_tokens=6000).invoke(
        [
            {"role": "system", "content": WRITER_PROMPT},
            {"role": "user", "content": f"Brief: {state['topic']}\n\nFindings:\n{digest}"},
        ]
    )
    brief = str(response.content)

    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "brief.md").write_text(brief)
    return {"brief": brief}


def build_graph():
    builder = StateGraph(TeamState)
    builder.add_node("plan", plan_node)
    builder.add_node("researcher", researcher_node)
    builder.add_node("critic", critic_node)
    builder.add_node("writer", writer_node)

    builder.add_edge(START, "plan")
    builder.add_conditional_edges("plan", fan_out_research, ["researcher"])
    builder.add_edge("researcher", "critic")
    builder.add_conditional_edges("critic", route_after_critic, ["researcher", "writer"])
    builder.add_edge("writer", END)

    return builder.compile()
