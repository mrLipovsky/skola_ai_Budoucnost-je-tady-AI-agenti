"""The model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
(ai-gateway repo, litellm/ on :24000). The gateway decides which engine
answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.

Two jobs use it: the reply in the chat (agent.py) and the memory manager
(memory.py). In a container, the environment sets these (see ../k8s/backend.yaml).
"""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
)
