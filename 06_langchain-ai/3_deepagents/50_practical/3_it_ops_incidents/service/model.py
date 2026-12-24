"""How the agent reaches a model: the AI gateway, by ALIAS.

The gateway is LiteLLM from the `ai-gateway` repo (`litellm/`, port 24000).
It decides which engine answers an alias. The alias carries the limits a
local model needs: max_tokens 8192 and timeout 3600 s for
`unsloth-gemma4-26b` (`litellm/config/unsloth.yaml` there).

On the laptop the gateway is http://localhost:24000/v1. In the cluster
k8s/agent-settings.yaml sets LITELLM_BASE_URL to the gateway on this Mac.
"""

import os

from dotenv import load_dotenv
from langchain.agents.middleware import wrap_model_call
from langchain_openai import ChatOpenAI

load_dotenv()

BASE_URL = os.getenv("LITELLM_BASE_URL", "http://localhost:24000/v1")
API_KEY = os.getenv("LITELLM_API_KEY", "sk-litellm-master")
# 26B in total, 4B active per token (MoE): about as fast as a 4B model, and it
# keeps the 10+ tools of a deep agent apart. The 4B aliases lose the plot here.
MODEL_ALIAS = os.getenv("DEEPAGENTS_MODEL", "unsloth-gemma4-26b")


def get_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=MODEL_ALIAS,
        base_url=BASE_URL,
        api_key=API_KEY,
        temperature=0,
        # the default is 600 s and then 2 silent retries. A local GPU can read a
        # long prompt for minutes, but a dead connection must not hang an incident.
        timeout=900,
        max_retries=1,
    )


@wrap_model_call
def retry_runaway(request, handler):
    """One more try for a reply that ran away.

    Now and then the 26B loops while it thinks, until max_tokens cuts it off:
    finish_reason "length", no content, no tool call. Every reply that ended
    by itself in our runs was below 7,800 tokens, so a cut is a loop, not a
    short budget. At temperature 0 the same prompt loops again, so the retry
    is a little warmer.
    """
    response = handler(request)
    message = response.result[-1]
    if message.response_metadata.get("finish_reason") == "length" and not getattr(message, "tool_calls", None):
        print(f"a reply ran away ({message.usage_metadata or {}}) - one more try at temperature 0.7", flush=True)
        response = handler(request.override(model=request.model.model_copy(update={"temperature": 0.7})))
    return response
