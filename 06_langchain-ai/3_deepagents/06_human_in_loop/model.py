"""How every lesson in this folder reaches a model: the AI gateway, by ALIAS.

No lesson here names an engine, a port or a weights file. Each one asks the
AI gateway - LiteLLM from the `ai-gateway` repo (`litellm/`, port 24000) -
for an ALIAS, and the gateway decides who answers. Change the alias below once
and every lesson in this folder changes with it - to the same weights with
thinking off (`unsloth-gemma4-26b-fast`), to another engine (`lms-gemma4-26b`)
or to a cloud model (`openai-gpt6-luna`), with no other edit.

The alias also carries the settings a local model cannot live without, and the
gateway states them once instead of every lesson repeating them
(`litellm/config/unsloth.yaml` in the ai-gateway repo):

    max_tokens 8192     the 26B THINKS before it answers on Unsloth, and the
                        thinking spends the reply budget. Too small and
                        `content` comes back empty with no error.
    timeout 3600 s      a local GPU reads a big agent prompt for minutes
                        before the first token.
    max_input_tokens    253952 - rejects an over-long prompt before the model
                        grinds on it for 10 minutes.

Before you run a lesson:

    1. Start Unsloth Studio (port 8888) and load
       `unsloth/gemma-4-26B-A4B-it-qat-GGUF`.
    2. Start the gateway, with UNSLOTH_API_KEY set in that shell:
           cd ai-gateway/litellm
           podman compose up -d
"""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

# Defaults match the gateway's compose.yml, so this works with no .env file
# in the lesson folder at all.
BASE_URL = os.getenv("LITELLM_BASE_URL", "http://localhost:24000/v1")
API_KEY = os.getenv("LITELLM_API_KEY", "sk-litellm-master")

# 26B total parameters, 4B active per token (MoE): about as fast as a 4B
# model, and large enough to drive a multi-tool harness. The 4B alias
# (`unsloth-gemma4-e4b`) is quicker but loses the plot in a deep agent's
# many-tool prompt.
MODEL_ALIAS = os.getenv("DEEPAGENTS_MODEL", "unsloth-gemma4-26b")


def get_model(temperature: float = 0) -> ChatOpenAI:
    """A chat model for a deep agent, named by alias.

    temperature=0: an agent that writes a different plan on Tuesday is a bug,
    not creativity.
    """
    return ChatOpenAI(
        model=MODEL_ALIAS,
        base_url=BASE_URL,
        api_key=API_KEY,
        temperature=temperature,
    )
