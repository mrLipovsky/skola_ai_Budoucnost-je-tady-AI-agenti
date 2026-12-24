import asyncio
import os
from collections.abc import AsyncIterable
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

from agent_framework import (
    AgentExecutorRequest,
    AgentExecutorResponse,
    AgentResponseUpdate,
    Executor,
    Message,
    WorkflowBuilder,
    WorkflowContext,
    WorkflowEvent,
    handler,
    response_handler,
)
from agent_framework.openai import OpenAIChatCompletionClient
from pydantic import BaseModel


"""
Sample: Human-in-the-loop Guessing Game

An agent guesses a number between 1 and 10, then a human guides it with
higher, lower, or correct. The loop continues until the human confirms correct.

Pattern:
- TurnManager coordinates between an AgentExecutor and a human.
- ctx.request_info() pauses the workflow and emits a request_info event.
- workflow.run(stream=True, responses=...) resumes the workflow with human input.
- @response_handler receives the human's response.
"""


# --- Data Models ---


class GuessOutput(BaseModel):
    """Structured output from the agent."""

    guess: int


@dataclass
class HumanFeedbackRequest:
    """Request sent to the human for feedback on the agent's guess."""

    prompt: str


# --- Executors ---


class TurnManager(Executor):
    """Coordinates turns between the agent and the human.

    - Kicks off the first agent turn.
    - After each agent reply, requests human feedback via ctx.request_info().
    - After each human reply, either finishes the game or prompts the agent again.
    """

    def __init__(self, id: str = "turn_manager"):
        super().__init__(id=id)

    @handler
    async def start(self, _: str, ctx: WorkflowContext[AgentExecutorRequest]) -> None:
        """Start the game by asking the agent for an initial guess."""
        user = Message("user", contents=["Start by making your first guess."])
        await ctx.send_message(
            AgentExecutorRequest(messages=[user], should_respond=True)
        )

    @handler
    async def on_agent_response(
        self, result: AgentExecutorResponse, ctx: WorkflowContext
    ) -> None:
        """Handle the agent's guess and request human guidance."""
        text = result.agent_response.text
        last_guess = GuessOutput.model_validate_json(text).guess

        prompt = (
            f"The agent guessed: {last_guess}. "
            "Type one of: higher (your number is higher than this guess), "
            "lower (your number is lower than this guess), correct, or exit."
        )
        # Pause workflow and request human feedback
        await ctx.request_info(
            request_data=HumanFeedbackRequest(prompt=prompt),
            response_type=str,
        )

    @response_handler
    async def on_human_feedback(
        self,
        original_request: HumanFeedbackRequest,
        feedback: str,
        ctx: WorkflowContext[AgentExecutorRequest, str],
    ) -> None:
        """Continue the game or finish based on human feedback."""
        reply = feedback.strip().lower()

        if reply == "correct":
            last_guess = original_request.prompt.split(": ")[1].split(".")[0]
            await ctx.yield_output(f"Guessed correctly! The number was {last_guess}.")
            return

        # Provide feedback to the agent to try again
        last_guess = original_request.prompt.split(": ")[1].split(".")[0]
        feedback_text = (
            f"Feedback: {reply}. Your last guess was {last_guess}. "
            f"Use this feedback to adjust and make your next guess (1-10)."
        )
        user_msg = Message("user", contents=[feedback_text])
        await ctx.send_message(
            AgentExecutorRequest(messages=[user_msg], should_respond=True)
        )


# --- Event Processing ---


async def process_event_stream(
    stream: AsyncIterable[WorkflowEvent],
) -> dict[str, str] | None:
    """Process events from the workflow stream to capture human feedback requests."""
    last_response_id: str | None = None
    requests: list[tuple[str, HumanFeedbackRequest]] = []

    async for event in stream:
        if event.type == "request_info" and isinstance(
            event.data, HumanFeedbackRequest
        ):
            requests.append((event.request_id, event.data))
        elif event.type == "output":
            if isinstance(event.data, AgentResponseUpdate):
                update = event.data
                # Skip updates with no text (the usage chunk, and the empty
                # end-of-stream update, which has no response_id or author).
                if not update.text:
                    continue
                response_id = update.response_id
                if response_id != last_response_id:
                    if last_response_id is not None:
                        print()
                    print(f"{update.author_name}: {update.text}", end="", flush=True)
                    last_response_id = response_id
                else:
                    print(update.text, end="", flush=True)
            elif isinstance(event.data, str) and "Guessed correctly" in event.data:
                print(f"\n{event.data}")

    # Handle pending human feedback requests
    if requests:
        responses: dict[str, str] = {}
        for request_id, request in requests:
            print(f"\nHITL: {request.prompt}")
            answer = input(
                "Enter higher/lower/correct/exit: "
            ).lower()  # noqa: ASYNC250
            if answer == "exit":
                print("Exiting...")
                return None
            responses[request_id] = answer
        return responses

    return None


# --- Main ---


async def main() -> None:
    """Run the human-in-the-loop guessing game workflow."""

    # Create agent - model: Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    guessing_agent = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    ).as_agent(
        name="GuessingAgent",
        instructions=(
            "You guess a number between 1 and 10. "
            "If the user says 'higher' or 'lower', adjust your next guess. "
            'You MUST return ONLY a JSON object exactly matching this schema: {"guess": <integer 1..10>}. '
            "No explanations or additional text."
        ),
        default_options={"response_format": GuessOutput},
    )

    turn_manager = TurnManager()

    # Build the workflow graph: TurnManager <-> Agent (guess loop with human feedback)
    workflow = (
        WorkflowBuilder(start_executor=turn_manager)
        .add_edge(
            turn_manager, guessing_agent
        )  # TurnManager sends AgentExecutorRequest to Agent
        .add_edge(
            guessing_agent, turn_manager
        )  # Agent sends AgentExecutorResponse back
    ).build()

    print("Think of a number between 1 and 10...")
    print("The agent will try to guess it!\n")

    # First run
    stream = workflow.run("start", stream=True)
    pending_responses = await process_event_stream(stream)

    # Loop until game is over
    while pending_responses is not None:
        stream = workflow.run(stream=True, responses=pending_responses)
        pending_responses = await process_event_stream(stream)

    print("\nWorkflow completed!")


if __name__ == "__main__":
    asyncio.run(main())
