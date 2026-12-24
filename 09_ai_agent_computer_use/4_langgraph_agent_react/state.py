"""State that flows through the ReAct graph."""

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages

from utils.screen_analyzer import ScreenState


class AgentState(TypedDict):
    # Conversation so far — the task, the model's turns, the tool results.
    # add_messages appends instead of replacing.
    messages: Annotated[list, add_messages]

    # What the screen looked like before the current turn. Replaced every
    # iteration; NOT part of `messages`, so the history holds one screenshot
    # at a time and the prompt does not grow by 800x500 pixels per step.
    screen: ScreenState | None

    # Mouse coordinate space, read once from the server (get_screen_size).
    screen_size: tuple[int, int] | None

    iteration: int
    max_iterations: int
