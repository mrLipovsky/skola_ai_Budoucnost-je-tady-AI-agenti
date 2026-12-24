import json
from typing import Any, Dict, List, Optional
from .base import Agent, AgentResponse
from ..clients import LLMClient, MCPClient, assistant_message, reasoning_of


class ReActAgent(Agent):
    """ReAct (Reason and Act) Agent implementation using MCP tools."""

    def __init__(
        self,
        name: str = "ReAct Agent",
        model: Optional[str] = None,  # None = MODEL_NAME, or the default alias
    ):
        super().__init__(name)
        self.llm = LLMClient(llm_model=model)
        self.mcp_client = MCPClient()
        self.max_iterations = 10
        self._connected = False

    async def connect(self):
        """Connect to the MCP tools server."""
        if not self._connected:
            await self.mcp_client.connect()
            self._connected = True

    async def disconnect(self):
        """Disconnect from the MCP tools server."""
        if self._connected:
            await self.mcp_client.disconnect()
            self._connected = False

    async def execute(self, task: str) -> AgentResponse:
        """Execute a task using ReAct pattern with MCP tools."""
        # Ensure we're connected
        await self.connect()

        actions_taken = []
        reasoning_steps = []

        # Get available tools from MCP server
        try:
            tool_schemas = await self.mcp_client.get_tools_definitions()
        except Exception as e:
            return AgentResponse(
                success=False,
                result=None,
                reasoning="Failed to get tools from MCP server",
                actions_taken=actions_taken,
                error=str(e),
            )

        # Build system prompt and add to history if this is the first message
        if not self.conversation_history:
            system_prompt = self._build_system_prompt()
            self.add_to_history({"role": "system", "content": system_prompt})

        # Add user message
        self.add_to_history({"role": "user", "content": task})

        for iteration in range(self.max_iterations):
            try:

                print(f"\n--- Iteration {iteration + 1} ---")
                print("Current conversation history:")
                for msg in self.conversation_history:
                    print(msg)
                print("--------------------------------------")

                # Call LLM with tools
                response = await self.llm.call(
                    messages=self.conversation_history,
                    tools=tool_schemas,
                )

                # Check if the response contains tool calls
                message = response.choices[0].message

                print(f"\n--- Iteration {iteration + 1} ---")
                print(f"LLM Response:")
                print(message)
                print(message.model_dump())
                print("--------------------------------------")

                # Reason: a thinking model (unsloth-gemma4-26b) returns its
                # thoughts in a separate field; others write them in content.
                thinking = reasoning_of(message)
                if thinking:
                    print(f"Assistant thinking: {thinking}")
                if message.content:
                    print(f"Assistant reasoning: {message.content}")

                if message.tool_calls:
                    self.add_to_history(assistant_message(message))

                    # Execute each tool call via MCP
                    for tool_call in message.tool_calls:
                        tool_name = tool_call.function.name
                        # A tool without parameters can come back as "".
                        tool_args = json.loads(tool_call.function.arguments or "{}")

                        reasoning_steps.append(f"Using tool: {tool_name}")

                        try:
                            # Call tool via MCP
                            tool_result = await self.mcp_client.call_tool(
                                tool_name, tool_args
                            )
                            actions_taken.append(f"{tool_name}({tool_args})")

                            # Add tool result to conversation
                            tool_message = {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": str(tool_result),  # Ensure it's a string
                            }

                            print("--- Tool Result ---")
                            print(f"Tool: {tool_name}({tool_args})")
                            print(f"Result: {tool_result}")
                            print("---------------------")

                            self.add_to_history(tool_message)

                        except Exception as e:
                            error_msg = f"Tool execution error: {str(e)}"
                            return AgentResponse(
                                success=False,
                                result=None,
                                reasoning=" -> ".join(reasoning_steps),
                                actions_taken=actions_taken,
                                error=error_msg,
                            )
                else:
                    # No tool calls, we have the final answer
                    content = message.content or ""
                    self.add_to_history({"role": "assistant", "content": content})
                    reasoning_steps.append("Generated final response")

                    return AgentResponse(
                        success=True,
                        result=content,
                        reasoning=" -> ".join(reasoning_steps),
                        actions_taken=actions_taken,
                    )

            except Exception as e:
                return AgentResponse(
                    success=False,
                    result=None,
                    reasoning=" -> ".join(reasoning_steps),
                    actions_taken=actions_taken,
                    error=f"LLM error: {str(e)}",
                )

        # Max iterations reached
        return AgentResponse(
            success=False,
            result=None,
            reasoning=" -> ".join(reasoning_steps),
            actions_taken=actions_taken,
            error="Max iterations reached without completing the task",
        )

    def _build_system_prompt(self) -> str:
        """Build the system prompt for ReAct pattern.

        No "Reason: / Act: / Observe:" labels in this prompt. With them, Gemma 4
        26B writes the whole loop as TEXT (tool calls and made-up results) and
        calls no tool: 2 of 2 runs, against 2 of 2 real tool calls without them.
        """
        return """You are an AI assistant that works in a loop of reasoning and acting (the ReAct pattern).

In each turn, think about what needs to be done next, then call ONE of the available tools. The tool's result comes back to you in the next message. Read it, and decide the next step.

Do not write tool calls or tool results as text. Use the tool-calling interface, and wait for the real result.

When the task is complete, answer without calling any more tools.

Important: Once you have all the information needed to answer the user's request, stop using tools and provide your final response."""
