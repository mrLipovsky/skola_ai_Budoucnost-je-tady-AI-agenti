# Basic LLM Chain

`1-openai.json`: Chat Trigger → **Basic LLM Chain** ← **OpenAI Chat Model** (`gpt-6-luna`).

The chain does not care which model is connected. To use another provider,
replace only the model sub-node and its credential:

| Provider | Chat model node | Credential type |
| -------- | --------------- | --------------- |
| OpenAI | OpenAI Chat Model | `openAiApi` |
| Anthropic | Anthropic Chat Model | `anthropicApi` |
| Google | Google Gemini Chat Model | `googlePalmApi` |
| xAI | xAI Grok Chat Model | `xAiApi` |
| Local Ollama | Ollama Chat Model | `ollamaApi` |
| Any OpenAI-compatible server (LiteLLM, vLLM, LM Studio) | OpenAI Chat Model | `openAiApi` with **Base URL** set |

A chain has no memory. Every message starts from zero. For a conversation, use
an agent with memory (`../../3-ai-agents/1-simple-agents`).
