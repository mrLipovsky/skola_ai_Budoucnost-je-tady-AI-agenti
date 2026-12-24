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
from datetime import datetime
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
@executor(id="do_something_node")
async def do_something_node(query: str, ctx: WorkflowContext[str]) -> None:

    ctx.set_state("query", query)

    now = datetime.now()
    await ctx.send_message(f"Started at {now}")


# Node 1
@executor(id="prepare_query_node")
async def prepare_query_node(message: str, ctx: WorkflowContext[str]) -> None:

    query = ctx.get_state("query")

    messages = [
        Message(
            role="system",
            contents=[
                "Improve the user query, so it can be used for a better web search. "
                "Reply with ONE search query only, at most 20 words. "
                "No options, no explanation."
            ],
        ),
        Message(
            role="user",
            contents=[f"User question: {query}, current Date: {datetime.now()}"],
        ),
    ]

    response = await model.get_response(messages)
    improved_query = response.messages[-1].text

    ctx.set_state("improved_query", improved_query)

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(improved_query)


# Node 2
@executor(id="api_call_node")
async def api_call_node(improved_query: str, ctx: WorkflowContext[str]) -> None:

    async with MCPStreamableHTTPTool(
        name="Tavily MCP Server",
        url=f"https://mcp.tavily.com/mcp/?tavilyApiKey={api_key}",
    ) as mcp_tool:

        search_results = await mcp_tool.call_tool("tavily_search", query=improved_query)

    # call_tool returns either a string or a list of Content objects.
    # Normalize it to plain text so the summarizer receives readable input.
    if isinstance(search_results, list):
        search_results = "\n".join(
            getattr(item, "text", str(item)) for item in search_results
        )

    ctx.set_state("search_result", search_results)

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done")


# Node 3
@executor(id="summarize_node")
async def summarize_node(message: str, ctx: WorkflowContext[str]) -> None:

    search_result = ctx.get_state("search_result")

    messages = [
        Message(
            role="system",
            contents=["You are an AI assistant focused on summarizing!"],
        ),
        Message(
            role="user",
            contents=[f"Summarize for me this information: \n\n ===\n{search_result}\n==="],
        ),
    ]

    response = await model.get_response(messages)
    summary = response.messages[-1].text

    ctx.set_state("summary", summary)

    # !!! IMPORTANT: Send message to next node
    # Otherwise, the workflow will not continue!
    await ctx.send_message(f"Done")


# Node 4
@executor(id="log_node")
async def log_node(message: str, ctx: WorkflowContext[str]) -> None:

    print("LogNode")

    print(ctx.state.export_state())

    # No need to send message, this is the last node\
    # DONE


async def main():

    # Build the workflow
    workflow = (
        WorkflowBuilder(start_executor=do_something_node)
        .add_edge(do_something_node, prepare_query_node)
        .add_edge(prepare_query_node, api_call_node)
        .add_edge(api_call_node, summarize_node)
        .add_edge(summarize_node, log_node)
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
        print("=== WORKFLOW EVENT ===")
        print(event)
        print("=== END WORKFLOW EVENT ===\n")

    shared_state = workflow._runner.state.export_state()
    print("=== FINAL SHARED STATE ===")
    print(shared_state)
    print("=== END FINAL SHARED STATE ===")


if __name__ == "__main__":

    # Run standard execution
    asyncio.run(main())
