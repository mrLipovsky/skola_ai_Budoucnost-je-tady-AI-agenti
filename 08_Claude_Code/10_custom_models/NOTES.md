# Project 10 = Custom models

## Two ways to point Claude Code at a custom model

**A) Settings file** — `.claude/settings.json` in the project, `env` block. Persistent, applies to
every `claude` session started in that project.

**B) Command line** — set the variables inline, right before the `claude` command. Nothing is
persisted; only that one session uses the custom model. Good for demos and for A/B-ing two models
in two terminals.

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-..." \
claude
```

Both forms are shown for every configuration below.

### Gotchas

- **The settings file wins.** If `.claude/settings.json` has an `env` block, its values override the
  ones you set on the command line. Delete (or rename) that block when you want form B to take
  effect — otherwise the command-line variables are silently ignored for the API calls.
- The prefix form applies to that single command only, and works in `bash` and `zsh`. Empty values
  (`ANTHROPIC_API_KEY=""`) are fine.
- `claude --settings '<json>'` is a third form — the same JSON as the settings file, passed as a
  flag: `claude --settings '{"env":{"ANTHROPIC_BASE_URL":"http://localhost:4000"}}'`.

### Reusable shortcuts

Wrap a configuration in a shell function in `~/.zshrc`:

```bash
claude-qwen() {
  ANTHROPIC_BASE_URL="http://localhost:4000" \
  ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
  ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
  ANTHROPIC_DEFAULT_SONNET_MODEL="lms-qwen3.5-9b" \
  ANTHROPIC_DEFAULT_OPUS_MODEL="lms-qwen3.5-9b" \
  ANTHROPIC_DEFAULT_HAIKU_MODEL="lms-qwen3.5-9b" \
  CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
  CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
  claude "$@"
}
```

Or keep each configuration in its own `.env` file and load it for one command:

```bash
set -a; source ./models/qwen.env; set +a; claude
```

---

### LMStudio (Local)
Need to enable Local Server in UI !!!

**Qwen 3.5 9B (Quantized)**

Does not work properly, tool calls are problem.

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:1234",
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen/qwen3.5-9b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen/qwen3.5-9b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen/qwen3.5-9b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:1234" \
ANTHROPIC_API_KEY="" \
ANTHROPIC_AUTH_TOKEN="" \
ANTHROPIC_DEFAULT_SONNET_MODEL="qwen/qwen3.5-9b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="qwen/qwen3.5-9b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="qwen/qwen3.5-9b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```


**GPT-OSS-20B (Quantized)**

Does not work properly, tool calls are problem.

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:1234",
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "openai/gpt-oss-20b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "openai/gpt-oss-20b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "openai/gpt-oss-20b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:1234" \
ANTHROPIC_API_KEY="" \
ANTHROPIC_AUTH_TOKEN="" \
ANTHROPIC_DEFAULT_SONNET_MODEL="openai/gpt-oss-20b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="openai/gpt-oss-20b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="openai/gpt-oss-20b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```


## Runpod - vLLM

### GPT-OSS 120B

Does not work properly, tool calls are problem.

```json
"env": {
    "ANTHROPIC_BASE_URL": "https://j8cjcikq0yeeyc-8000.proxy.runpod.net",
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "openai/gpt-oss-120b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "openai/gpt-oss-120b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "openai/gpt-oss-120b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="https://j8cjcikq0yeeyc-8000.proxy.runpod.net" \
ANTHROPIC_API_KEY="" \
ANTHROPIC_AUTH_TOKEN="" \
ANTHROPIC_DEFAULT_SONNET_MODEL="openai/gpt-oss-120b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="openai/gpt-oss-120b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="openai/gpt-oss-120b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```

### Qwen 3.5 35B

Does not work properly, tool calls are problem.

```json
"env": {
    "ANTHROPIC_BASE_URL": "https://v4thm4unvhcgjq-8000.proxy.runpod.net",
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "Qwen/Qwen3.5-35B-A3B-GPTQ-Int4",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "Qwen/Qwen3.5-35B-A3B-GPTQ-Int4",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "Qwen/Qwen3.5-35B-A3B-GPTQ-Int4",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="https://v4thm4unvhcgjq-8000.proxy.runpod.net" \
ANTHROPIC_API_KEY="" \
ANTHROPIC_AUTH_TOKEN="" \
ANTHROPIC_DEFAULT_SONNET_MODEL="Qwen/Qwen3.5-35B-A3B-GPTQ-Int4" \
ANTHROPIC_DEFAULT_OPUS_MODEL="Qwen/Qwen3.5-35B-A3B-GPTQ-Int4" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="Qwen/Qwen3.5-35B-A3B-GPTQ-Int4" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```




# THE BEST - LiteLLM + Local (vLLM)

Qwen 3.5 - 9B

Works, with mistakes, but main painpoint is limited context size.

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:4000",
    "ANTHROPIC_API_KEY": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_AUTH_TOKEN": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "local-qwen3.5-9b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "local-qwen3.5-9b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "local-qwen3.5-9b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_DEFAULT_SONNET_MODEL="local-qwen3.5-9b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="local-qwen3.5-9b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="local-qwen3.5-9b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```



# THE BEST - LiteLLM + LMStudio

GPT-OSS-20B (Quantized)

Works, with mistakes, but main painpoint is limited context size.

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:4000",
    "ANTHROPIC_API_KEY": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_AUTH_TOKEN": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "lms-gpt-oss-20b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "lms-gpt-oss-20b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "lms-gpt-oss-20b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_DEFAULT_SONNET_MODEL="lms-gpt-oss-20b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="lms-gpt-oss-20b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="lms-gpt-oss-20b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```

Qwen 3.5 - 9B

Works, with mistakes, but main painpoint is limited context size.

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:4000",
    "ANTHROPIC_API_KEY": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_AUTH_TOKEN": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "lms-qwen3.5-9b",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "lms-qwen3.5-9b",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "lms-qwen3.5-9b",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_DEFAULT_SONNET_MODEL="lms-qwen3.5-9b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="lms-qwen3.5-9b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="lms-qwen3.5-9b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```


# THE BEST - LiteLLM + RunPod.io (vLLM)

Qwen 3.5 35B (Quantized)
https://console.runpod.io/deploy?template=bj6wpgkit1&ref=59ep3odb

Works, not perfect though.

Run on A100 80GB PCIe - 1.3$/hr

```json
"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:4000",
    "ANTHROPIC_API_KEY": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_AUTH_TOKEN": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-4-20250514",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-4-20250514",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-4-20250514",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_DEFAULT_SONNET_MODEL="claude-sonnet-4-20250514" \
ANTHROPIC_DEFAULT_OPUS_MODEL="claude-opus-4-20250514" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="claude-haiku-4-20250514" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```


# THE BEST - LiteLLM + OpenRouter

Qwen3 Coder 480B A35B
https://openrouter.ai/qwen/qwen3-coder

Works, not perfect though.

```json

"env": {
    "ANTHROPIC_BASE_URL": "http://localhost:4000",
    "ANTHROPIC_API_KEY": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_AUTH_TOKEN": "sk-Y1H-Ak3g_slhJ4B4Qv5rdQ",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen3-coder",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen3-coder",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen3-coder",
    "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
```

```bash
ANTHROPIC_BASE_URL="http://localhost:4000" \
ANTHROPIC_API_KEY="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_AUTH_TOKEN="sk-Y1H-Ak3g_slhJ4B4Qv5rdQ" \
ANTHROPIC_DEFAULT_SONNET_MODEL="qwen3-coder" \
ANTHROPIC_DEFAULT_OPUS_MODEL="qwen3-coder" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="qwen3-coder" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```
