# 20 · Middleware — code that runs around the agent loop

`create_agent` runs one loop: **model → tools → model → … → answer**. A
middleware is code that plugs into that loop at fixed points. It can watch a
step, change it, or stop it. You add it with one argument:

```python
agent = create_agent(
    model=llm,
    tools=[...],
    middleware=[ModelCallLimitMiddleware(run_limit=10), PIIMiddleware("email"), ...],
)
```

LangChain 1.x builds more and more of its features this way:
summarization, human-in-the-loop, retries, guardrails, tools. This lesson
first shows how a middleware works, then the built-in ones.

## The 6 hooks

```
invoke()
  │
  ├── before_agent ............................. once, at the start
  │
  │   ┌───────────────────────────────────────── the agent loop
  ├──▶│ before_model                             before every model call
  │   │ wrap_model_call( handler → MODEL )       AROUND every model call
  │   │ after_model                              after every model call
  │   │ wrap_tool_call( handler → TOOL )         AROUND every tool call
  │   └──────────────── back to before_model, until the model answers
  │
  └── after_agent .............................. once, at the end
```

| Hook | Gets | Returns | Typical use |
|---|---|---|---|
| `before_agent` / `after_agent` | `state: AgentState`, `runtime: Runtime` | a state update, or `None` | open / close a resource (a shell session) |
| `before_model` / `after_model` | `state: AgentState`, `runtime: Runtime` | a state update, `jump_to`, or `None` | trim or clean messages, count calls, stop |
| `wrap_model_call` | `request: ModelRequest`, handler | the model response | retry, fallback, change the prompt or the tools, cache |
| `wrap_tool_call` | `request: ToolCallRequest`, handler | the tool message | retry, catch errors, fake a tool, log |

The runtime is the one from lesson 14. `request.runtime` in `wrap_model_call`
is a `Runtime` too. `request.runtime` in `wrap_tool_call` is a `ToolRuntime`:
the very same object that the tool gets, with `state`, `tool_call_id`,
`config` and `tools` on top.

**The order** (`1_how_it_works.py` prints it):

- `before_*` hooks run in list order: `middleware=[outer, inner]` → outer, then inner.
- `after_*` hooks run in reverse order: inner, then outer.
- `wrap_*` hooks nest like an onion: outer → inner → model or tool → inner → outer.

### Like ASP.NET Core

| ASP.NET Core | LangChain |
|---|---|
| `app.Use(async (ctx, next) => { …; await next(); … })` | `wrap_model_call(request, handler)`: code before and after `handler(request)` |
| The order of `app.Use(...)` calls | The order in `middleware=[...]`. The first one is the outer layer |
| Do not call `next()` → short-circuit, for example a 403 | Do not call `handler()`, or return `{"jump_to": "end"}` from `before_model` |
| `HttpContext` | `request` (model, messages, tools), `state`, `runtime` |
| One pipeline per HTTP request | Two pipelines: one per model call, one per tool call. Plus the `before_*` / `after_*` steps |

### Two ways to write one

```python
# 1. a class - for several hooks, or for settings in __init__
class Tracer(AgentMiddleware):
    def before_model(self, state: AgentState, runtime: Runtime): ...
    def wrap_model_call(self, request: ModelRequest, handler):
        response = handler(request)   # the next middleware, or the model
        return response

# 2. a decorator - for one hook
@before_model(can_jump_to=["end"])
def no_passwords(state: AgentState, runtime: Runtime):
    if "password" in state["messages"][-1].text.lower():
        return {"messages": [AIMessage("Please ask IT.")], "jump_to": "end"}
```

`@dynamic_prompt` from lesson 14 is a short form of `wrap_model_call` that
only changes the system prompt.

## The scripts

| File | Middlewares | What it shows |
|---|---|---|
| `1_how_it_works.py` | your own: `Tracer`, `@wrap_model_call`, `@before_model` | all 6 hooks and their order. A guard that stops the agent with no model call |
| `2_limits.py` | `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware` | an agent that loops forever, stopped 3 ways. A budget per thread |
| `3_reliability.py` | `ModelRetryMiddleware`, `ModelFallbackMiddleware`, `ToolRetryMiddleware`, `ToolErrorMiddleware` | a model that is down, a tool that times out, a tool that gets bad input |
| `4_context.py` | `ContextEditingMiddleware` | old tool results become `[cleared]` for the model, but stay in the state |
| `5_guardrails.py` | `PIIMiddleware` | `redact`, `mask`, `block` and `hash`, on user input and on tool results |
| `6_tool_selection.py` | `LLMToolSelectorMiddleware`, `LLMToolEmulator` | an LLM picks 3 of 12 tools. An LLM fakes a tool that charges a card |
| `7_agent_tools.py` | `FilesystemFileSearchMiddleware`, `ShellToolMiddleware`, `TodoListMiddleware` | middlewares that bring their own tools: glob/grep, a shell in Podman, a plan |
| `model.py` | | the model (Gemma 4 E4B in Unsloth Studio) and `title()` |
| `workspace/` | | 3 small files for `7_agent_tools.py` |

Two built-in middlewares have their own lessons:

- **`SummarizationMiddleware`** → lesson 15, `15_agent_short_term_memory/4_summarize.py`.
  Before each model call (`before_model`) it summarizes old messages and
  **rewrites the saved state**. Compare it with `4_context.py` here.
- **`HumanInTheLoopMiddleware`** → lesson 30, `30_human_in_loop`. In
  `after_model` it pauses the agent before a tool runs. A person approves,
  edits or rejects the call, and `Command(resume=...)` continues. It needs a
  checkpointer.

### `1_how_it_works.py` — the hooks in order

Two `Tracer` instances, `outer` and `inner`, print every hook call during one
question with one tool call. Part 2 writes hooks as functions: `timer` measures
each model call, and `no_passwords` answers "Please ask IT" without a model
call.

Two instances of one class need two names. Override the `name` property, or
`create_agent` stops with `Please remove duplicate middleware instances`.
`PIIMiddleware` and `ToolCallLimitMiddleware` do this by themselves: their
names include the PII type or the tool name.

### `2_limits.py` — stop a loop

The tool `get_build_status` always says "RUNNING - check again", so the agent
never stops by itself.

| # | Setup | Result |
|---|---|---|
| 1 | no middleware, `recursion_limit=10` | `GraphRecursionError` after 5 checks: no answer |
| 2 | `ModelCallLimitMiddleware(run_limit=4)` | ends with "Model call limits exceeded: run limit (4/4)" |
| 3 | `ToolCallLimitMiddleware(tool_name="get_build_status", run_limit=3)` | call 4 gets "Do not call it again". The model writes a real answer: "still running" |
| 4 | `ModelCallLimitMiddleware(thread_limit=3)` + checkpointer | questions 1-3 are answered, question 4 is not |

`run_limit` counts in one `invoke()`. `thread_limit` counts in the whole
conversation, and the count lives in the saved state.
`ModelCallLimitMiddleware` takes `exit_behavior="end"` or `"error"`.
`ToolCallLimitMiddleware` takes `"continue"` (the default), `"end"` or `"error"`.

### `3_reliability.py` — try again, fall back, survive

The broken model is real: a `ChatOpenAI` with `base_url="http://localhost:1/v1"`
and `max_retries=0`. The OpenAI client retries by itself, so turn that off
when the middleware does the retries.

```python
middleware=[
    ModelFallbackMiddleware(llm),                              # outer
    ModelRetryMiddleware(max_retries=2, on_failure="error"),   # inner
]
# -> 3 calls to the broken model, then 1 to the fallback
```

**The trap:** `on_failure="continue"` is the default. Then the retry
middleware returns an error **answer** ("Model call failed after 3 attempts
…"), not an exception. The fallback around it never sees a failure, and never
runs. Part 3a shows it. The same rule holds in ASP.NET: an inner middleware
that swallows the exception hides it from the outer one.

The fallback also does not remember: **every** model call starts with the
broken model again.

On the tool side:

- **No middleware**: a tool exception ends the run. `create_agent` turns only
  argument errors into messages for the model.
- **`ToolRetryMiddleware(retry_on=(TimeoutError,))`**: the model never sees
  the 2 timeouts. Retry only errors that can heal by themselves.
- **`ToolErrorMiddleware(on_error)`**: your function turns an exception into
  text for the model, or returns `None` to raise it as usual. The model then
  says "XYZ is unknown" and does not crash.

### `4_context.py` — clear old tool results

Each `read_log` result is about 1600 tokens. With
`ClearToolUsesEdit(trigger=2_000, keep=1)`:

```
model sees ~ 1639 tokens, tool results: ['6304 chars']
model sees ~ 1724 tokens, tool results: ['[cleared]', '6336 chars']
model sees ~ 1791 tokens, tool results: ['[cleared]', '[cleared]', '6296 chars']
```

The checkpointer still holds all 3 logs (about 4990 tokens). The last
question, "Which day had the most errors?", still gets the right answer. The
model's own earlier answers ("Monday: 3") stay in the context. Only the raw
logs go.

| | `ContextEditingMiddleware` | `SummarizationMiddleware` (lesson 15) |
|---|---|---|
| Hook | `wrap_model_call` | `before_model` |
| Changes | a copy for the model | the saved state |
| Removes | old tool results | old messages, replaced by a summary |
| Costs | nothing | one extra model call |

The default `trigger` is 100,000 tokens. The demo uses 2,000 so that you
can see it work.

### `5_guardrails.py` — personal data

| Part | Middleware | The model gets |
|---|---|---|
| 1 | `PIIMiddleware("email", strategy="redact")` | `my email is [REDACTED_EMAIL]`. The answer: "Jana \| [REDACTED_EMAIL]" |
| 2 | `PIIMiddleware("credit_card", strategy="mask")` | `**** **** **** 1111` (only numbers that pass the Luhn check) |
| 3 | `PIIMiddleware("api_key", detector=r"sk-[A-Za-z0-9]{20,}", strategy="block")` | nothing. `PIIDetectionError` is raised before the model call |
| 4 | `"email"` with `hash`, and `"ip"` with `redact`, both `apply_to_tool_results=True` | `<email_hash:37839f77>`, `<email_hash:4b25efba>`, `[REDACTED_IP]`. It still counts 2 emails |

PII runs in `before_model` and returns the cleaned messages as a state
update. So the **cleaned** text is what the checkpointer saves. It checks the
last user message by default. Use `apply_to_output=True` to check the
model's answer, and `apply_to_tool_results=True` for tool results.

### `6_tool_selection.py` — fewer tools, fake tools

- **`LLMToolSelectorMiddleware(model=llm, max_tools=3)`**: the main model sees
  2-3 tools (about 420-775 chars of schema), not 12 (2975 chars). The selector
  runs before **every** model call. One question with one tool round costs 2
  extra LLM calls.
- **The selector can be wrong.** In 1 run of 5, it gave the parcel question
  `get_weather`, `get_stock_price` and `get_news`, and the agent said "I do
  not have a parcel tracking tool". Use `always_include=["..."]` for tools
  that must always be there.
- **`LLMToolEmulator(tools=["charge_card"], model=llm)`**: `get_order_total`
  runs for real. `charge_card` raises `RuntimeError` in its code, but it never
  runs: an LLM writes a fake JSON receipt. Always pass `model=`. Without it,
  the emulator uses a deprecated Anthropic default and needs
  `langchain-anthropic`.

Here both use the agent's model, because Unsloth holds one model at a time.
In production, use a small, cheap model for the selector.

### `7_agent_tools.py` — middlewares that bring tools

These middlewares put tools into `AgentMiddleware.tools`. You do not pass
them in `tools=[...]`.

| Middleware | Tools | Hooks |
|---|---|---|
| `FilesystemFileSearchMiddleware(root_path=...)` | `glob_search`, `grep_search` | none, only tools. Paths are virtual: `/` is `root_path`, and `..` is refused |
| `ShellToolMiddleware(workspace_root=..., execution_policy=...)` | `shell` | `before_agent` opens one shell, `after_agent` closes it |
| `TodoListMiddleware()` | `write_todos` | `wrap_model_call` adds the planning prompt. `after_model` refuses 2 parallel `write_todos` calls |

The shell runs in a container:

```python
ShellToolMiddleware(
    workspace_root=WORKSPACE,                 # mounted at the same path
    execution_policy=DockerExecutionPolicy(
        binary="podman",                      # any docker-compatible CLI
        image="python:3.12-slim-trixie",      # the default image has no /bin/bash
        network_enabled=False,                # the default
    ),
)
```

- `HostExecutionPolicy` runs the shell on your machine. The model can then
  change anything that your user can change. Use it only in a throw-away
  sandbox.
- The default image `python:3.12-alpine3.19` has no `/bin/bash`, and
  `/bin/bash` is the default shell. Use an image that has bash.
- **A bug in langchain 1.4.7**
  ([#39363](https://github.com/langchain-ai/langchain/issues/39363), open):
  when a command's output has no final newline, for example
  `printf "%.2f" $total`, the end marker lands on the same line. The call
  waits 30 s, returns an empty result, and restarts the shell. E4B then
  invents a number: one run said 621.20 EUR, but the right total is 917.70.
  `end_output_with_newline` in the script is a 6-line `wrap_tool_call` fix.
  It is also a good example of a middleware that changes a tool call.

## Middlewares in provider packages

These need a cloud provider, so this lesson has no code for them. All of
them use the same hooks.

| Package | Middleware | What it does | Hook |
|---|---|---|---|
| `langchain-anthropic` | `AnthropicPromptCachingMiddleware` | marks the prompt for Anthropic's prompt cache | `wrap_model_call` |
| | `ClaudeBashToolMiddleware` | gives Claude its native bash tool | `wrap_model_call` |
| | `StateClaudeTextEditorMiddleware`, `FilesystemClaudeTextEditorMiddleware` | Claude's native text editor tool, with files in the state or on disk | `wrap_model_call` |
| | `StateClaudeMemoryMiddleware`, `FilesystemClaudeMemoryMiddleware` | Claude's native memory tool, in the state or on disk | `wrap_model_call` |
| | `StateFileSearchMiddleware` | glob and grep over files in the state | tools only |
| `langchain-openai` | `OpenAIModerationMiddleware` | checks the traffic with OpenAI's moderation endpoint | `before_model`, `after_model` |
| | `OpenAIAutoModeMiddleware` | lets low-risk tool calls run and blocks risky ones (OpenAI Decisions) | `wrap_tool_call` |
| | `OpenAIModelRouterMiddleware` | picks the agent's model per request (OpenAI Decisions) | `before_agent`, `wrap_model_call` |
| `langchain-fireworks` | `FireworksPromptCachingMiddleware` | uses the thread id for Fireworks prompt-cache affinity | `wrap_model_call` |
| `langchain-typesafe` (experimental) | `AutoModeMiddleware`, `ModelRouterMiddleware` | the same two jobs as OpenAI's, with TypeSafe | |
| `langchain` | `ProviderToolSearchMiddleware` | the provider loads tool schemas only when needed. Anthropic and OpenAI only | `wrap_model_call` |

## All 16 built-in middlewares in `langchain` 1.4.7

| Middleware | Hooks | Where |
|---|---|---|
| `SummarizationMiddleware` | `before_model` | lesson 15 |
| `HumanInTheLoopMiddleware` | `after_model`, `wrap_tool_call` | lesson 30 |
| `ModelCallLimitMiddleware` | `before_model`, `after_model` | `2_limits.py` |
| `ToolCallLimitMiddleware` | `after_model` | `2_limits.py` |
| `ModelRetryMiddleware` | `wrap_model_call` | `3_reliability.py` |
| `ModelFallbackMiddleware` | `wrap_model_call` | `3_reliability.py` |
| `ToolRetryMiddleware` | `wrap_tool_call` | `3_reliability.py` |
| `ToolErrorMiddleware` | `wrap_tool_call` | `3_reliability.py` |
| `ContextEditingMiddleware` | `wrap_model_call` | `4_context.py` |
| `PIIMiddleware` | `before_model`, `after_model` | `5_guardrails.py` |
| `LLMToolSelectorMiddleware` | `wrap_model_call` | `6_tool_selection.py` |
| `LLMToolEmulator` | `wrap_tool_call` | `6_tool_selection.py` |
| `FilesystemFileSearchMiddleware` | tools only | `7_agent_tools.py` |
| `ShellToolMiddleware` | `before_agent`, `after_agent` | `7_agent_tools.py` |
| `TodoListMiddleware` | `wrap_model_call`, `after_model` | `7_agent_tools.py` |
| `ProviderToolSearchMiddleware` | `wrap_model_call` | table above, no code |

## Run

Same local model as lessons 01–30: `unsloth/gemma-4-E4B-it-qat-GGUF` in
Unsloth Studio on `http://localhost:8888/v1`, with `UNSLOTH_API_KEY` in `.env`
(see `.env.example`) or in your shell. `7_agent_tools.py` also needs Podman
running. With Docker, change `binary="podman"` to `"docker"`.

```bash
uv sync

uv run 1_how_it_works.py
uv run 2_limits.py
uv run 3_reliability.py
uv run 4_context.py
uv run 5_guardrails.py
uv run 6_tool_selection.py
uv run 7_agent_tools.py
```

## What to remember

- **The order in `middleware=[...]` is the design.** The first middleware is
  the outer layer. An inner middleware that turns an error into an answer
  hides it from the outer one (`3_reliability.py`, part 3a).
- **Always set a limit.** The default `recursion_limit` is 9,999 graph steps.
  `ModelCallLimitMiddleware` caps cost and time. `ToolCallLimitMiddleware`
  is softer: the model gets the message and still writes a real answer.
- **Decide where a change lands.** `before_model` / `after_model` return
  state updates, so the checkpointer saves the change (PII, summary).
  `wrap_model_call` changes only the request that goes to the model (context
  editing, tool selection).
- **Middleware costs calls.** The selector, the emulator and the summarizer
  each call an LLM. The selector does it before every model call.
- **A todo list is the model's own claim.** In 1 run of 3, the answer was
  complete, but the list still said `in_progress` and `pending`. Do not use
  `state["todos"]` as proof that the work is done.
- **A middleware can bring tools and state.** `TodoListMiddleware` adds
  `todos`. The limit middlewares add private counters.

## What we saw

Measured on 2026-10-24 with Gemma 4 E4B on this Mac, every script 2 times or
more. The answers below were right in every run, unless the table says
otherwise.

| Script | Time | Notes |
|---|---|---|
| `1_how_it_works.py` | 2.6–3.1 s | the order is the same as in the table above. `no_passwords` blocked with 0 model calls |
| `2_limits.py` | 12.4–13.6 s | E4B loops on "check again" every time: 5 checks to the crash, 4 to the model limit, 3 to the tool limit |
| `3_reliability.py` | 12.9–13.2 s | the broken model fails at once (connection refused). The pauses are 0.5 s + 1 s |
| `4_context.py` | 9.4–9.9 s | the model sees ~1800 tokens at most, the state holds ~4990 |
| `5_guardrails.py` | 2.9–4.6 s | the first prompt said "use the tools" with no tools, and E4B wrote fake tool calls as text. Now the tool line goes only to agents with tools |
| `6_tool_selection.py` | 14.5–20.7 s | the selector missed `track_package` in 1 of 5 runs of the parcel question |
| `7_agent_tools.py` | 22–31 s | 3 of 3 runs right after 4 fixes (below). Before the fixes, 3 of 10 runs were right in all 3 parts |

The E4B fixes in `7_agent_tools.py`:

1. A comma list in `include` (`'*.md,*.txt'`) or a leading slash
   (`'/returns_policy.md'`) matches no file. Now the prompt says: list all
   files with `glob_search('**/*')`, read a file through `path`, and never set
   `include`.
2. E4B copied `refunds.md` wrong every time (`refund s.md`, `refundns.md`).
   The file is now `returns_policy.md`, in a flat `workspace/`.
3. With "the shipping policy" in the question, E4B looked for a file called
   `shipping policy`. The question now names `shipping_policy.md`.
4. E4B sometimes sent Python code to bash. One run took 2:31. The prompt now
   says "bash commands, not Python code". And `end_output_with_newline` stops
   the 30 s timeouts.
