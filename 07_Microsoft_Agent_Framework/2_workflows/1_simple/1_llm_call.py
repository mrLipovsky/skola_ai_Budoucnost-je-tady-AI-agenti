import asyncio
import os
from agent_framework import (
    WorkflowBuilder,
    WorkflowContext,
    executor,
    MCPStreamableHTTPTool,
    Message,
)
from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("TAVILY_API_KEY")

# model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
model = OpenAIChatCompletionClient(
    model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
)


# Node 1
@executor(id="joke_node")
async def joke_node(theme: str, ctx: WorkflowContext[str]) -> None:

    ctx.set_state("theme", theme)

    messages = [
        Message(role="system", contents=["You are a hilarious person!"]),
        Message(role="user", contents=[f"Generate a joke on theme: {theme}"]),
    ]

    response = await model.get_response(messages)

    await ctx.yield_output(response)

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done")


# Node 2
@executor(id="story_node")
async def story_node(message: str, ctx: WorkflowContext[str]) -> None:

    theme = ctx.get_state("theme")

    messages = [
        Message(role="system", contents=["You are a storyteller!"]),
        Message(role="user", contents=[f"Generate a story for theme: {theme}"]),
    ]

    response = await model.get_response(messages)

    await ctx.yield_output(response)

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done")


# Node 3
@executor(id="meme_node")
async def meme_node(message: str, ctx: WorkflowContext[str]) -> None:

    theme = ctx.get_state("theme")

    async with MCPStreamableHTTPTool(
        name="Tavily MCP Server",
        url=f"https://mcp.tavily.com/mcp/?tavilyApiKey={api_key}",
    ) as mcp_tool:

        messages = [
            Message(
                role="system",
                contents=[
                    "You are a meme searcher! Always search the web with your tools "
                    "first, then reply with the memes you found and their links."
                ],
            ),
            Message(role="user", contents=[f"Find a meme for theme: {theme}"]),
        ]

        # Sync
        # Pass the server's tools, not the server: mcp_tool.functions.
        # A bare chat client does not unpack the MCP server object - here it fails
        # with "Object of type MCPStreamableHTTPTool is not JSON serializable".
        # An Agent unpacks it for you (see 1_single_agent/4_agent_mcp).
        response = await model.get_response(
            messages,
            options={
                "tools": mcp_tool.functions,
                "tool_choice": "auto",
            },
        )
        print(response)

    await ctx.yield_output(response)

    # No need to send message, this is the last node\
    # DONE


async def main():

    # Build the workflow
    workflow = (
        WorkflowBuilder(start_executor=joke_node)
        .add_edge(joke_node, story_node)
        .add_edge(story_node, meme_node)
        .build()
    )

    print("Starting workflow...\n")

    # result = await workflow.run("space exploration")

    # print("\n=== WORKFLOW EVENTS ===")
    # for event in result:
    #     print("*****")
    #     print(event)
    #     print("*****")

    # print("\n=== WORKFLOW OUTPUTS ===")
    # outputs = result.get_outputs()
    # for output in outputs:
    #     print("---")
    #     print(output)
    #     print("---")

    async for event in workflow.run("space exploration", stream=True):
        if event.type == "output":
            print("---")
            print(event.executor_id)
            print("---")
            print(event.data)
            print("---")


if __name__ == "__main__":

    # Run standard execution
    asyncio.run(main())
