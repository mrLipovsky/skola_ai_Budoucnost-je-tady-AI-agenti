import asyncio
import os

from agent_framework import (
    Agent,
    Message,
    Executor,
    WorkflowBuilder,
    WorkflowContext,
    handler,
)
from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

load_dotenv()


class Writer(Executor):
    """Custom executor that owns a domain specific agent responsible for generating content.

    This class demonstrates:
    - Attaching a ChatAgent to an Executor so it participates as a node in a workflow.
    - Using a @handler method to accept a typed input and forward a typed output via ctx.send_message.
    """

    agent: Agent

    def __init__(self, id: str = "writer"):

        # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
        model = OpenAIChatCompletionClient(
            model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
            base_url="http://localhost:8888/v1",
            api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
        )

        # agent
        self.agent = Agent(
            client=model,
            instructions="You are an excellent content writer. You create new content and edit contents based on the feedback.",
            tools=[],
        )

        # Associate the agent with this executor node. The base Executor stores it on self.agent.
        super().__init__(id=id)

    @handler
    async def handle(
        self, message: Message, ctx: WorkflowContext[list[Message], str]
    ) -> None:
        """Generate content using the agent and forward the updated conversation.

        Contract for this handler:
        - message is the inbound user ChatMessage.
        - ctx is a WorkflowContext that expects a list[ChatMessage] to be sent downstream.

        Pattern shown here:
        1) Seed the conversation with the inbound message.
        2) Run the attached agent to produce assistant messages.
        3) Forward the cumulative messages to the next executor with ctx.send_message.
        """
        # Start the conversation with the incoming user message.
        messages: list[Message] = [message]
        # Run the agent and extend the conversation with the agent's messages.
        response = await self.agent.run(messages)
        messages.extend(response.messages)
        # Forward the accumulated messages to the next executor in the workflow.
        await ctx.send_message(messages)


class Reviewer(Executor):
    """Custom executor that owns a review agent and completes the workflow.

    This class demonstrates:
    - Consuming a typed payload produced upstream.
    - Yielding the final text outcome to complete the workflow.
    """

    agent: Agent

    def __init__(self, id: str = "reviewer"):

        # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
        model = OpenAIChatCompletionClient(
            model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
            base_url="http://localhost:8888/v1",
            api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
        )

        # agent
        self.agent = Agent(
            client=model,
            instructions="You are an excellent content reviewer. You review the content and provide feedback to the writer.",
            tools=[],
        )

        super().__init__(id=id)

    @handler
    async def handle(
        self, messages: list[Message], ctx: WorkflowContext[list[Message], str]
    ) -> None:
        """Review the full conversation transcript and complete with a final string.

        This node consumes all messages so far. It uses its agent to produce the final text,
        then signals completion by yielding the output.
        """
        # The transcript ends with the writer's (assistant) message. A local server
        # (llama.cpp, Unsloth) treats a last assistant message as text to CONTINUE,
        # not as a finished turn. So end with a user turn that asks for the review.
        review_request = Message(
            role="user",
            contents=["Review the content above and give feedback to the writer."],
        )
        response = await self.agent.run([*messages, review_request])
        await ctx.yield_output(response.text)


async def main():
    """Build and run a simple two node agent workflow: Writer then Reviewer."""

    # Instantiate the two agent backed executors.
    writer = Writer()
    reviewer = Reviewer()

    # Build the workflow using the fluent builder.
    # Set the start node and connect an edge from writer to reviewer.
    workflow = (
        WorkflowBuilder(start_executor=writer).add_edge(writer, reviewer).build()
    )

    # Run the workflow with the user's initial message.
    # For foundational clarity, use run (non streaming) and print the workflow output.
    events = await workflow.run(
        Message(
            role="user",
            contents=["Create a slogan for a new electric SUV that is affordable and fun to drive."],
        )
    )
    # The terminal node yields output; print its contents.
    outputs = events.get_outputs()
    if outputs:
        print(outputs[-1])


if __name__ == "__main__":
    asyncio.run(main())
