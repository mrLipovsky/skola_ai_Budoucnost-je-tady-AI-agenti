"""The LLM: the OpenAI SDK, pointed at the AI gateway.

The gateway is LiteLLM from the ai-gateway repo (litellm/, port 24000). The
framework asks it for an ALIAS, and the gateway decides which engine answers.
The default alias is Gemma 4 26B A4B on Unsloth Studio. To use another model,
change MODEL_NAME, not the code.
"""

import logging
import os
from typing import Any, Dict, List, Optional, Type, TypeVar

import instructor
from openai import AsyncOpenAI
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_BASE_URL = "http://localhost:24000/v1"
DEFAULT_API_KEY = "sk-litellm-master"  # the gateway's local master key
DEFAULT_MODEL = "unsloth-gemma4-26b"


class LLMClient:
    """OpenAI-compatible client for the AI gateway (LiteLLM proxy)."""

    def __init__(self, llm_model: Optional[str] = None):
        self.base_url = os.getenv("LITELLM_BASE_URL", DEFAULT_BASE_URL)
        self.api_key = os.getenv("LITELLM_API_KEY", DEFAULT_API_KEY)
        self.llm_model = llm_model or os.getenv("MODEL_NAME", DEFAULT_MODEL)

        self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)

        # Structured outputs. JSON mode puts the schema in the prompt and asks
        # for a JSON object, so it also works for dict fields that a strict
        # json_schema cannot describe (WorkflowTaskOutput.variables).
        self.instructor_client = instructor.from_openai(
            self.client, mode=instructor.Mode.JSON
        )

        logger.info("LLM client: model %s via %s", self.llm_model, self.base_url)

    async def call(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ):
        """Chat completion through the gateway. Returns the OpenAI response as-is."""
        kwargs: Dict[str, Any] = {
            "model": self.llm_model,
            "messages": messages,
            "temperature": temperature,
        }
        # No max_tokens means the gateway's own value for the alias (8192 for
        # the Gemma aliases). Thinking and the answer share that budget.
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
            kwargs["parallel_tool_calls"] = False

        try:
            return await self.client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            raise

    async def call_structured(
        self,
        messages: List[Dict[str, Any]],
        response_model: Type[T],
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        max_retries: int = 3,
    ) -> T:
        """Structured response with Instructor. It validates the JSON against
        the Pydantic model and asks again (up to max_retries) if it does not fit."""
        kwargs: Dict[str, Any] = {
            "model": self.llm_model,
            "messages": messages,
            "response_model": response_model,
            "temperature": temperature,
            "max_retries": max_retries,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        try:
            return await self.instructor_client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error("Instructor structured output failed: %s", e)
            raise


def assistant_message(message) -> Dict[str, Any]:
    """The assistant turn to put back in the history: role, content, tool calls.

    Not `message.model_dump()`: that also carries fields such as
    `reasoning_content`, `refusal` and `annotations`, and some engines reject
    unknown or null fields in a request.
    """
    entry: Dict[str, Any] = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        entry["tool_calls"] = [
            {
                "id": tool_call.id,
                "type": "function",
                "function": {
                    "name": tool_call.function.name,
                    "arguments": tool_call.function.arguments,
                },
            }
            for tool_call in message.tool_calls
        ]
    return entry


def reasoning_of(message) -> Optional[str]:
    """The model's thinking, if the engine returned one.

    LiteLLM puts it in `reasoning_content`. The OpenAI SDK does not declare
    that field, so it lands in `model_extra`.
    """
    return getattr(message, "reasoning_content", None) or (message.model_extra or {}).get(
        "reasoning_content"
    )
