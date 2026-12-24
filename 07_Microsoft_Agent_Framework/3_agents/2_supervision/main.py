# Copyright (c) Microsoft. All rights reserved.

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
from agent_framework.orchestrations import GroupChatBuilder
from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)

"""
Sample: Group Chat Orchestration (manager-directed)

What it does:
- Demonstrates the generic GroupChatBuilder with a language-model manager directing two agents.
- The manager coordinates a researcher and a writer to solve a task.
- Uses the default group chat orchestration pipeline shared with Magentic.

Prerequisites:
- Gemma 4 26B running in Unsloth Studio, UNSLOTH_API_KEY set (see 0_model/unsloth).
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
        instructions=(
            "Gather concise facts that help a teammate answer the question. "
            "Reply with short bullet points only. Do not write the final answer "
            "or the action plan - the Writer does that."
        ),
        client=model,
    )

    writer = Agent(
        name="Writer",
        description="Synthesizes a polished answer using the gathered notes.",
        instructions="Compose clear and structured answers using any notes provided.",
        client=model,
    )

    workflow = (
        GroupChatBuilder(
            participants=[researcher, writer],
            orchestrator_agent=Agent(
                name="Coordinator",
                client=model,
                instructions=(
                    "You are coordinating a team conversation to solve the user's task. "
                    "The Researcher gathers facts. The Writer turns them into the final answer. "
                    "The task is done only after the Writer has written the final answer."
                ),
            ),
            # Emit each participant's turn as an "intermediate" event so we can
            # stream the conversation as the manager directs it.
            intermediate_output_from=[researcher, writer],
        )
        .build()
    )

    task = "Outline the core considerations for planning a community hackathon, and finish with a concise action plan."

    print("\nStarting Group Chat Workflow...\n")
    print(f"TASK: {task}\n")

    last_response_id: str | None = None
    async for event in workflow.run(task, stream=True):
        if event.type in ("intermediate", "output"):
            data = event.data
            if isinstance(data, AgentResponseUpdate):
                # Skip updates with no text (the usage chunk, and the empty
                # end-of-stream update, which has no response_id or author).
                if not data.text:
                    continue
                # Handle the streaming agent update as it's produced
                if data.response_id != last_response_id:
                    if last_response_id is not None:
                        print()
                    print(f"\n{data.author_name}:", end=" ", flush=True)
                    last_response_id = data.response_id
                print(data.text, end="", flush=True)
            # The orchestrator does not send the whole transcript at the end. Its
            # final "output" is the Coordinator's closing message, and the branch
            # above prints it as "Coordinator:".

    print("\n\nWorkflow completed.")


if __name__ == "__main__":
    asyncio.run(main())
