# Unsloth Studio (local model)

Runs the same example as the `openai` folder, but against a model served
locally by [Unsloth Studio](https://unsloth.ai) instead of the OpenAI API.

Unsloth exposes an OpenAI-compatible API, so we reuse the OpenAI client from
`agent_framework.openai` and point `base_url` at the local server - the same
trick as the `lmstudio` and `ollama` folders. See `01_llm_api/09_unsloth` for
the engine itself.

This is the model that **every other folder of this lesson uses**
(`1_single_agent`, `2_workflows`, `3_agents`).

## Prerequisites

1. Install Unsloth Studio and load the **`unsloth/gemma-4-26B-A4B-it-qat-GGUF`**
   model (Models → Hub). The server listens on `http://localhost:8888`.
2. Create an API key (**Settings → API → API keys**). Unlike LM Studio,
   Unsloth answers `401` on every route without a real key. Copy
   `.env.example` to `.env` and paste it in:

   ```
   UNSLOTH_API_KEY=sk-...
   ```

## Things that differ from OpenAI

| What | Why it matters |
|:--|:--|
| `OpenAIChatCompletionClient`, not `OpenAIChatClient` | `OpenAIChatClient` calls the **Responses API** and lets the server keep the chat history (`previous_response_id`). Unsloth answers `'previous_response_id' is not supported`, so the second turn of a chat fails. `OpenAIChatCompletionClient` calls the Chat Completions API and sends the whole history every time. |
| Real API key | Any string works in LM Studio. Here it is `401`. |
| The 26B always thinks | It thinks before every answer, and thinking spends the same token budget. Unsloth sets no limit by default, so we set none. If you set `max_tokens`, make it big (8192): too small a budget gives an **empty** reply and no error. |
| Thinking is in `reasoning_content` | `OpenAIChatCompletionClient` drops this field, so you never see the thinking. `main-reasoning.py` adds a `response_parser` that keeps it as a `text_reasoning` content. |

## Run

```bash
uv run main.py            # answer only (call + streaming)
uv run main-reasoning.py  # thinking + answer (call + streaming)
```
