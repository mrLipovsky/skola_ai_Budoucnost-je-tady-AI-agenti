import os
import asyncio
from agent_framework import Message, MCPStdioTool
from agent_framework.openai import OpenAIChatClient
from dotenv import load_dotenv

load_dotenv()


async def main():

    # model
    model = OpenAIChatClient(
        model="gpt-5.4-nano",
        api_key=os.getenv("OPENAI_API_KEY"),
    )

    messages = [
        Message(
            role="system",
            contents=[
                "You are a helpful assistant. Use the browser tools to look things "
                "up on the web. Do not ask questions back."
            ],
        ),
        Message(role="user", contents=["Find on the web: What is a price of MSFT?"]),
    ]

    async with MCPStdioTool(
        name="Playwright MCP Server",
        command="npx",
        args=["@playwright/mcp@latest"],
    ) as mcp_tool:
        # Sync
        # Pass the server's tools, not the server: mcp_tool.functions.
        # A bare chat client does not unpack the MCP server object - the model sees
        # the tools, but each call fails with 'Requested function ... not found'.
        # An Agent unpacks it for you (see 1_single_agent/4_agent_mcp).
        response = await model.get_response(
            messages,
            options={
                "tools": mcp_tool.functions,
                "tool_choice": "auto",
            },
        )
        print(response)


if __name__ == "__main__":
    asyncio.run(main())
