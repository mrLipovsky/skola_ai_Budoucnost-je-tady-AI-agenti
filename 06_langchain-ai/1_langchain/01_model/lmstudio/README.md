# LM Studio (local model)

Runs the same example as the `openai` folder, but against a model served
locally by [LM Studio](https://lmstudio.ai/) instead of the OpenAI API.

## Prerequisites

1. Install LM Studio and download the **`google/gemma-4-e4b`** model.
2. Start the local server (LM Studio → Developer → Start Server, or the
   headless `lms server start`). It listens on `http://localhost:1234`.

LM Studio exposes an OpenAI-compatible API, so we reuse `langchain_openai`'s
`ChatOpenAI` and just point `base_url` at the local server. No API key is
required (any non-empty string works).

## Run

```bash
uv run main.py
```
