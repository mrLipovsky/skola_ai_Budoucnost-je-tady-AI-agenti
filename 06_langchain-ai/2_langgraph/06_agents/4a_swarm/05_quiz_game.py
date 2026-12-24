"""
Quiz Game — Stateful back-and-forth with shared mutable state

Pattern: A QuizMaster and ScoreKeeper share a custom state that
tracks scores and question counts. Demonstrates extending SwarmState
with custom fields that agents read and update via tools.

  QuizMaster ◄──► ScoreKeeper
       (shared state: score, questions_asked)

How the tools reach the state:
- read: a `runtime: ToolRuntime` parameter (hidden from the model) gives `runtime.state`
- write: the tool returns `Command(update={...})` with the new value AND its ToolMessage
- each agent gets `state_schema=QuizAgentState`, so the fields exist inside the agent
  and flow back to the swarm
"""

import asyncio
from typing import NotRequired

from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())  # read local .env file

from langchain.agents import AgentState, create_agent
from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from langgraph_swarm import SwarmState, create_handoff_tool, create_swarm

model = ChatOpenAI(model="gpt-5.4-nano")


# ── Custom state with quiz fields ────────────────────────────────

# No adding reducer here: an agent returns its WHOLE state to the swarm, so a
# reducer that adds would count every point twice. The tools write the new total.
class QuizState(SwarmState):
    score: NotRequired[int]
    questions_asked: NotRequired[int]


class QuizAgentState(AgentState):
    """The same fields inside each agent - else the tools cannot see them."""

    score: NotRequired[int]
    questions_asked: NotRequired[int]


# ── Domain tools ─────────────────────────────────────────────────

QUIZ_QUESTIONS = [
    {"q": "What planet is known as the Red Planet?", "a": "mars"},
    {"q": "What is the chemical symbol for gold?", "a": "au"},
    {"q": "In what year did the Titanic sink?", "a": "1912"},
    {"q": "What is the largest ocean on Earth?", "a": "pacific"},
    {"q": "Who wrote 'Romeo and Juliet'?", "a": "shakespeare"},
]


def _reply(runtime: ToolRuntime, text: str, **update) -> Command:
    """A tool that changes the state must also return its ToolMessage."""
    return Command(update={**update, "messages": [ToolMessage(text, tool_call_id=runtime.tool_call_id)]})


@tool
def get_next_question(runtime: ToolRuntime) -> Command:
    """Get the next quiz question."""
    questions_asked = runtime.state.get("questions_asked", 0)
    if questions_asked >= len(QUIZ_QUESTIONS):
        return _reply(runtime, "NO_MORE_QUESTIONS")
    q = QUIZ_QUESTIONS[questions_asked]
    return _reply(runtime, f"Question {questions_asked + 1}: {q['q']}", questions_asked=questions_asked + 1)


@tool
def check_answer(user_answer: str, runtime: ToolRuntime) -> Command:
    """Check the user's answer to the last question asked. Returns 'correct' or 'incorrect'."""
    question_index = runtime.state.get("questions_asked", 0) - 1
    if question_index < 0:
        return _reply(runtime, "No question was asked yet.")
    correct = QUIZ_QUESTIONS[question_index]["a"]
    if correct.lower() in user_answer.lower():
        return _reply(runtime, f"correct — The answer is indeed '{correct}'.",
                      score=runtime.state.get("score", 0) + 1)
    return _reply(runtime, f"incorrect — The correct answer was '{correct}'.")


@tool
def get_score_report(runtime: ToolRuntime) -> str:
    """Generate a score report."""
    score = runtime.state.get("score", 0)
    questions_asked = runtime.state.get("questions_asked", 0)
    total = len(QUIZ_QUESTIONS)
    return (
        f"Score Report:\n"
        f"  Correct: {score}/{questions_asked} answered\n"
        f"  Total available: {total}\n"
        f"  Accuracy: {(score / questions_asked * 100) if questions_asked else 0:.0f}%"
    )


# ── Handoff tools ────────────────────────────────────────────────

transfer_to_scorekeeper = create_handoff_tool(
    agent_name="scorekeeper",
    description="Transfer to ScoreKeeper to check an answer and update the score.",
)
transfer_to_quizmaster = create_handoff_tool(
    agent_name="quizmaster",
    description="Transfer to QuizMaster to ask the next question.",
)

# ── Agents ───────────────────────────────────────────────────────

quizmaster = create_agent(
    model,
    tools=[get_next_question, transfer_to_scorekeeper],
    system_prompt=(
        "You are the QuizMaster. Your job:\n"
        "1. Ask quiz questions one at a time using get_next_question.\n"
        "2. When the user answers, transfer to ScoreKeeper to check it.\n"
        "3. If there are no more questions, say the quiz is over and ask "
        "the user if they want to see their score.\n\n"
        "Be encouraging and fun!"
    ),
    state_schema=QuizAgentState,
    name="quizmaster",
)

scorekeeper = create_agent(
    model,
    tools=[check_answer, get_score_report, transfer_to_quizmaster],
    system_prompt=(
        "You are the ScoreKeeper. Your job:\n"
        "1. Use check_answer to verify the user's answer.\n"
        "2. Tell the user if they were correct or incorrect.\n"
        "3. Transfer back to QuizMaster for the next question.\n"
        "4. If asked for a score report, use get_score_report.\n\n"
        "Keep it brief — just report the result and hand off."
    ),
    state_schema=QuizAgentState,
    name="scorekeeper",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [quizmaster, scorekeeper],
    default_active_agent="quizmaster",
    state_schema=QuizState,
)
app = workflow.compile(checkpointer=InMemorySaver())


# ── Streaming helper ─────────────────────────────────────────────


async def stream_conversation(messages: list[dict], config: dict) -> None:
    async for chunk in app.astream(
        {"messages": messages},
        config,
        stream_mode="updates",
        subgraphs=True,
    ):
        if isinstance(chunk, tuple) and len(chunk) == 2:
            namespace, data = chunk
            subgraph_name = (
                namespace[-1].split(":")[0] if namespace and ":" in namespace[-1] else (namespace[-1] if namespace else "main")
            )
            if isinstance(data, dict):
                for node_name, node_data in data.items():
                    print(f"\n{'='*60}")
                    print(f"[{subgraph_name}] Node: {node_name}")
                    print(f"{'='*60}")
                    if "messages" in node_data:
                        messages_out = node_data["messages"]
                        if not isinstance(messages_out, list):
                            messages_out = [messages_out]
                        for message in messages_out:
                            print(f"\n  {type(message).__name__}")
                            if isinstance(message, AIMessage):
                                if message.content:
                                    print(f"  {message.content[:500]}")
                                if message.tool_calls:
                                    print("\n  Tool Calls:")
                                    for tc in message.tool_calls:
                                        print(f"    -> {tc['name']}({tc['args']})")
                            elif isinstance(message, ToolMessage):
                                print(f"  {message.name} Result:")
                                result = str(message.content)[:300]
                                print(f"    {result}")


# ── Run ──────────────────────────────────────────────────────────


async def main():
    config = {"configurable": {"thread_id": "quiz-1"}}

    print("\n>>> Turn 1: Start the quiz")
    await stream_conversation(
        [{"role": "user", "content": "Let's play a quiz!"}],
        config,
    )

    print("\n\n>>> Turn 2: Answer a question")
    await stream_conversation(
        [{"role": "user", "content": "I think it's Mars."}],
        config,
    )

    print("\n\n>>> Turn 3: Answer another question")
    await stream_conversation(
        [{"role": "user", "content": "Gold's symbol is Au."}],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
