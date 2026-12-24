"""The tools: an MCP v2 client for the tools server in ../1_mcp.

Built on `mcp.client.Client`, the client of the official SDK 2.x (the same
client as lesson 02_MCP/v2, folders `2_mcpserver`).

MCP v2 (2026-07-28) is stateless. "Connect" sends one `server/discover`
request and keeps an HTTP client open. There is no initialize handshake and no
session id, and every tool call is one independent POST. So one MCPClient can
run many tool calls at the same time (the WorkflowAgent does that).
"""

import json
import logging
import os
from contextlib import AsyncExitStack
from typing import Any, Dict, List, Optional

from mcp.client import Client
from mcp.types import TextContent, Tool

logger = logging.getLogger(__name__)

DEFAULT_SERVER_URL = "http://127.0.0.1:8002/mcp"


class MCPClient:
    """Client for the MCP tools server."""

    def __init__(self, server_url: Optional[str] = None):
        self.server_url = server_url or os.getenv("MCP_SERVER_URL", DEFAULT_SERVER_URL)
        self._client: Optional[Client] = None
        self._stack: Optional[AsyncExitStack] = None

    # `async with MCPClient() as mcp:` works too.
    async def __aenter__(self) -> "MCPClient":
        await self.connect()
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self.disconnect()

    @property
    def client(self) -> Client:
        if self._client is None:
            raise RuntimeError("MCPClient is not connected. Call connect() first.")
        return self._client

    async def connect(self):
        """Open the client. A URL makes the SDK pick Streamable HTTP."""
        if self._client is not None:
            return
        stack = AsyncExitStack()
        try:
            self._client = await stack.enter_async_context(Client(self.server_url))
        except Exception as e:
            await stack.aclose()
            logger.error("Failed to connect to MCP server at %s: %s", self.server_url, e)
            raise
        self._stack = stack
        logger.info(
            "Connected to MCP server at %s (protocol %s)",
            self.server_url,
            self._client.protocol_version,
        )

    async def disconnect(self):
        """Close the client. Must run in the same task and event loop as connect()."""
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self._client = None
        logger.info("Disconnected from MCP server")

    async def ping(self):
        """Ping the server to check the connection."""
        return await self.client.send_ping()

    async def list_tools(self) -> List[Tool]:
        """List all tools the server offers."""
        return (await self.client.list_tools()).tools

    async def call_tool(self, tool_name: str, parameters: dict) -> str:
        """Call a tool and return its text for the model.

        A failed tool does not raise: the result has `is_error=True`, and its
        text says what went wrong ("Error executing tool ..."). The model reads
        that text like any other result, and can try again.
        """
        try:
            result = await self.client.call_tool(tool_name, parameters)
        except Exception as e:
            # Transport or protocol failure, for example the server is down.
            error_msg = f"Error calling tool '{tool_name}': {e}"
            logger.error(error_msg)
            return error_msg

        text_parts = [c.text for c in result.content if isinstance(c, TextContent)]
        if not text_parts and result.structured_content is not None:
            text_parts = [json.dumps(result.structured_content)]
        text = "\n".join(text_parts) or "No response content"

        if result.is_error:
            logger.warning("Tool %s returned an error: %s", tool_name, text)
        return text

    async def get_tools_definitions(self) -> List[Dict[str, Any]]:
        """MCP tools as OpenAI function-calling tool definitions."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema,
                },
            }
            for tool in await self.list_tools()
        ]
