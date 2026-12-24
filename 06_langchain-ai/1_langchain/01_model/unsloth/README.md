# Unsloth Studio (local model)

Runs the same example as the `openai` folder, but against a model served
locally by [Unsloth Studio](https://unsloth.ai) instead of the OpenAI API.

Unsloth exposes an OpenAI-compatible API, so we reuse `langchain_openai`'s
`ChatOpenAI` and just point `base_url` at the local server - the same trick as
the `lmstudio` folder. See `01_llm_api/09_unsloth` for the engine itself.

## Prerequisites

1. Install Unsloth Studio and load the **`unsloth/gemma-4-E4B-it-qat-GGUF`**
   model (Models → Hub). Turn on **Settings → API → Model auto-switch**.
   The server listens on `http://localhost:8888`.
2. Create an API key (**Settings → API → API keys**). Unlike LM Studio,
   Unsloth answers `401` on every route without a real key. Copy
   `.env.example` to `.env` and paste it in:

   ```
   UNSLOTH_API_KEY=sk-...
   ```

## Three things that differ from LM Studio

| What | Why it matters |
|:--|:--|
| Real API key | Any string works in LM Studio. Here it is `401`. |
| `max_tokens=8192` | The model thinks first, and thinking spends the same budget. Too small a budget gives an **empty** reply and no error. |
| Thinking is in `reasoning_content` | `ChatOpenAI` drops this field, so you never see the thinking. `main-reasoning.py` uses `ChatDeepSeek`, which keeps it. |

## Run

```bash
uv run main.py            # ChatOpenAI - answer only
uv run main-reasoning.py  # ChatDeepSeek - thinking + answer
```
