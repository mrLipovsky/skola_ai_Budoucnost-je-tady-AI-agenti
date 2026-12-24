"""State for the Plan-Execute agent."""

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages

from utils.screen_analyzer import ScreenState


class PlanStep(TypedDict):
    step_number: int
    description: str
    status: str  # "pending" | "completed"


class PlanExecuteState(TypedDict):
    # The execute subgraph's ReAct history (AI turns + tool results). The
    # planner and replanner do NOT read it - they read the screen.
    messages: Annotated[list, add_messages]

    task: str
    plan: list[PlanStep]

    # What the screen looked like at the last analysis. Not in `messages`.
    screen: ScreenState | None
    screen_size: tuple[int, int] | None

    # Inner loop (one plan step): ReAct iterations
    execution_iterations: int
    max_execution_iterations: int

    # Outer loop: how many times we have replanned
    replan_count: int
    max_replans: int

    task_completed: bool
    should_continue: bool

    # For the hierarchical log: plan->execute->replan is one "big cycle"
    big_cycle_count: int
    node_step_count: int
