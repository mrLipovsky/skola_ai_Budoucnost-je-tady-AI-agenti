"""How the agents reach a model — the same indirection as
Version_2/9_ai_agents_practically: name a JOB on the gateway in ../0_infra,
never a provider or a model.

    agent     vision + tool calling   (the operator loop)
    planner   vision, prose out       (plan / replan)

Version_2 hard-coded `ChatOpenAI(model="gpt-4.1")` in three node files. Here
"try Muse instead of Gemma" is one line in ../0_infra/litellm_config.yaml and
zero lines in this folder.
"""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

# Defaults match ../0_infra/docker-compose.yml and .env.example, so this works
# with no .env at all.
GATEWAY_URL = os.getenv("LLM_GATEWAY_URL", "http://localhost:4200/v1")
GATEWAY_KEY = os.getenv("LLM_GATEWAY_KEY", "sk-computer-use")


def get_model(
    alias: str = "agent",
    *,
    temperature: float = 0,
    reasoning_effort: str | None = None,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    """A chat model, by job.

    `reasoning_effort` is forwarded to LM Studio through the gateway (the
    config re-admits it under `allowed_openai_params`); "none" turns Gemma 4's
    thinking off. Left as None, the model thinks before it answers - measured
    on the click-the-red-square probe that is what makes it pixel-accurate,
    at the price of a few hundred tokens per step. See ../0_infra/README.md.

    temperature=0: a computer-use agent that clicks somewhere different on
    Tuesday is a bug, not creativity.
    """
    kwargs = {}
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return ChatOpenAI(
        model=alias,
        base_url=GATEWAY_URL,
        api_key=GATEWAY_KEY,
        temperature=temperature,
        **kwargs,
    )
