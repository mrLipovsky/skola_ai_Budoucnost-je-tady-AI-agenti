import asyncio
import os
import logging

from agent_framework import (
    Agent,
    AgentResponseUpdate,
    ChatContext,
    Message,
    chat_middleware,
)
from agent_framework.orchestrations import GroupChatBuilder, GroupChatState
from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)

"""
Sample: Group Chat with Simple Speaker Selector Function

What it does:
- Demonstrates the select_speakers() API for GroupChat orchestration
- Uses a pure Python function to control speaker selection based on conversation state
- Alternates between researcher and writer agents in a simple round-robin pattern
- Shows how to access conversation history, round index, and participant metadata

Key pattern:
    def select_next_speaker(state: GroupChatState) -> str | None:
        # state contains: task, participants, conversation, history, round_index
        # Return participant name to continue, or None to finish
        ...
"""


@chat_middleware
async def end_with_user_turn(context: ChatContext, call_next) -> None:
    """Make sure the request to the model ends with a user message.

    In a group chat the last message an agent gets is the turn of ANOTHER agent,
    and that is an assistant message. OpenAI answers it. A local server (llama.cpp,
    Unsloth) does not: it treats a last assistant message as text to CONTINUE,
    so the agent replies with nothing. A user turn at the end fixes that.
    It is a new list, so the extra message stays in this one request.
    """
    if context.messages and context.messages[-1].role == "assistant":
        context.messages = [
            *context.messages,
            Message(role="user", contents=["It is your turn now. Reply to the conversation above."]),
        ]
    await call_next()


def select_next_speaker(state: GroupChatState) -> str:
    """Simple speaker selector that alternates between researcher and writer.

    This function demonstrates the core pattern:
    1. Examine the current state of the group chat
    2. Decide who should speak next
    3. Return participant name

    Note: Use max_rounds in GroupChatBuilder to control when to stop,
    since the selection function must always return a valid participant name.

    Args:
        state: GroupChatState dataclass containing:
            - current_round: int - current round index (starting from 0)
            - participants: OrderedDict[str, str] - participant names -> descriptions
            - conversation: list[Message] - full conversation history

    Returns:
        Name of next speaker
    """
    # Get the last speaker from conversation
    last_speaker = None
    for msg in reversed(state.conversation):
        if msg.author_name and msg.author_name in state.participants:
            last_speaker = msg.author_name
            break

    # Simple alternation: researcher → writer → researcher → writer
    if last_speaker == "Researcher":
        return "Writer"
    return "Researcher"


async def main() -> None:
    # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    model = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
        middleware=[end_with_user_turn],
    )

    researcher = Agent(
        name="Researcher",
        description="Collects relevant background information.",
        instructions="Gather concise facts that help answer the question. Be brief.",
        client=model,
    )

    writer = Agent(
        name="Writer",
        description="Synthesizes a polished answer using the gathered notes.",
        instructions="Compose a clear, structured answer using any notes provided.",
        client=model,
    )

    # Two ways to specify participants:
    # 1. List form - uses agent.name attribute: .participants([researcher, writer])
    # 2. Dict form - explicit names: .participants(researcher=researcher, writer=writer)
    workflow = (
        GroupChatBuilder(
            participants=[researcher, writer],
            selection_func=select_next_speaker,
            orchestrator_name="Orchestrator",
            # Emit each participant's turn as an "intermediate" event so we can
            # stream the conversation as it unfolds.
            intermediate_output_from=[researcher, writer],
            max_rounds=4,
        )
        .build()
    )

    task = "What are the key benefits of using async/await in Python?"

    print("\nStarting Group Chat with Simple Speaker Selector...\n")
    print(f"TASK: {task}\n")
    print("=" * 80)

    last_response_id: str | None = None
    async for event in workflow.run(task, stream=True):
        if event.type in ("intermediate", "output"):
            data = event.data
            if isinstance(data, AgentResponseUpdate):
                # Skip updates with no text (the usage chunk, and the empty
                # end-of-stream update, which has no response_id or author).
                if not data.text:
                    continue
                # Stream each participant's turn as it is produced.
                if data.response_id != last_response_id:
                    if last_response_id is not None:
                        print()
                    print(f"\n[{data.author_name}]")
                    last_response_id = data.response_id
                print(data.text, end="", flush=True)
            # The orchestrator does not send the whole transcript at the end. Its
            # final "output" is one message ("...reached the maximum number of
            # rounds."), and the branch above prints it as [Orchestrator].

    print("\nWorkflow completed.")


if __name__ == "__main__":
    asyncio.run(main())
