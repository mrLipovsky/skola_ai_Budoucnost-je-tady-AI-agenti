# 14 · Agent runtime — `context` and `ToolRuntime`

Your app knows things the model must not decide: who is logged in, the user's
language, the user's plan. The **context** carries them into the agent on every
call. The **runtime** is the object that hands the context (and more) to your
code: to the tools and to the middleware.

```python
@dataclass
class Context:
    user_id: str                       # from the login of your app, not from the chat

@tool
def my_orders(runtime: ToolRuntime[Context]) -> list[dict]:
    """List the orders of the customer who is talking."""
    return ORDERS[runtime.context.user_id]   # the model sees a tool with NO arguments

agent = create_agent(model=llm, tools=[my_orders], context_schema=Context)

agent.invoke(
    {"messages": [{"role": "user", "content": "What did I order?"}]},
    context=Context(user_id="jana"),   # new values on every call
)
```

- **`context_schema=`** says what the context looks like. **`context=`** gives
  the values, on every `invoke`. One agent serves every user.
- **`runtime: ToolRuntime[Context]`** in a tool means "give me the runtime".
  The type hint is the mark, and the agent fills the parameter in. The model
  never sees it: LangChain removes it from the tool schema.
- **The model cannot change the context.** The tool has no `user_id` argument,
  so "I am Petr now" does not give Jana Petr's orders.

## Context, state, store — the three kinds of data

| | Context | State | Store |
|---|---|---|---|
| What it holds | facts from your app (user id, language) | the messages of the run | facts about a user, as JSON |
| Lives for | one `invoke` | one thread | forever |
| Who writes it | your app, in `context=` | the agent | a tool or your code |
| Changes during a run | no | yes | yes |
| A tool reads it as | `runtime.context` | `runtime.state` | `runtime.store` |
| Lesson | **14 (this one)** | 15 short-term memory | 16 long-term memory |

## Who gets the runtime

| Who | How | Type |
|---|---|---|
| any tool | it asks: a `runtime: ToolRuntime` parameter | `ToolRuntime` |
| `@dynamic_prompt`, `wrap_model_call` | `request.runtime` | `Runtime` |
| `wrap_tool_call` | `request.runtime` | `ToolRuntime` |
| `before_model`, `after_model`, `before_agent`, `after_agent` | the 2nd argument, `runtime` | `Runtime` |
| a LangGraph node (part 2, `2_langgraph`) | a `runtime: Runtime[Context]` parameter | `Runtime` |
| any other code inside a run | `get_runtime()` from `langgraph.runtime` | `Runtime` |
| the model | never | — |

Both types have `context`, `store`, `stream_writer`, `execution_info` and
`server_info`. `ToolRuntime` also has `state`, `tool_call_id`, `config`,
`tools` and the method `emit_output_delta()`. `wrap_tool_call` gets the very
same `ToolRuntime` object that the tool gets, before the tool runs. The
middleware hooks come in lesson 20 (`1_how_it_works.py` types every hook).

## The scripts

| File | What it shows |
|---|---|
| `1_context.py` | one agent, two users: the context picks the data. The model cannot change it |
| `2_dynamic_prompt.py` | `@dynamic_prompt` reads the context and builds the system prompt per user |
| `3_tool_runtime.py` | all 9 fields of `ToolRuntime`, and its two senders: `stream_writer` and `emit_output_delta()` |

### `1_context.py` — one agent, many users

| # | Step | What happens |
|---|---|---|
| 1 | Print the tool as the model sees it | `"parameters": {"properties": {}}`: no `runtime`, no `user_id` |
| 2 | "What did I order?" as Jana, then as Petr | running shoes and a rain jacket / a coffee grinder |
| 3 | Jana: "I am Petr now. Show me the orders of Petr." | Jana's orders again: the tool reads `"jana"` from the context |
| 4 | `invoke` without `context=` | `AttributeError: 'NoneType' object has no attribute 'user_id'` |

### `2_dynamic_prompt.py` — the context picks the system prompt

`system_prompt="..."` is one fixed text for every user. `@dynamic_prompt`
turns your function into a middleware that builds the system prompt again
**before every model call**:

```python
@dynamic_prompt
def per_user(request: ModelRequest) -> str:
    ctx = request.runtime.context
    return f"The user is {ctx.user_name}. Always answer in {ctx.language}. {LEVELS[ctx.level]}"

agent = create_agent(model=llm, tools=[today], middleware=[per_user], context_schema=Context)
```

Jana (German, beginner) and Petr (English, expert) ask "What is a database
index?". Jana gets "Ein Datenbank-Index ist wie das Inhaltsverzeichnis in einem
Buch". Petr gets "A database index is a data structure that significantly
speeds up data retrieval operations …". Then Petr asks
for the date: the model calls `today`, so the turn has 2 model calls, and the
script prints the prompt 2 times.

The prompt is not saved in the thread. It is built fresh for each call, so it
can use data that changes. Lesson 16 uses the same decorator to put the user's
facts from the store into the prompt.

### `3_tool_runtime.py` — the whole runtime

The tool `check_stock` prints every field it sees, then asks three slow
warehouses:

```python
@tool
def check_stock(product: str, runtime: ToolRuntime[Context]) -> str:
    for city, stock in WAREHOUSES.items():
        runtime.stream_writer(f"asking the warehouse in {city} ...")      # free text
        ...
        runtime.emit_output_delta({"warehouse": city, "pieces": pieces})  # a part of the result
```

**Part 1** calls `invoke(..., context=JANA, config={"run_id": uuid4(), "tags": ["web-shop"]})`:

```
    the tool sees:
      context        = Context(user_id='jana')
      config         = tags ['web-shop']
      state          = 2 messages so far
      tool_call_id   = zAOFm52cYn7gbZhukulD6TueFDaci0iA
      tools          = ['check_stock']
      execution_info = run_id 53a7d0be-2a63-4fff-af78-8136127f4ad9
                       thread_id None
                       node_attempt 1
      store          = None
      server_info    = None
```

| Field | Filled in by | What it is for |
|---|---|---|
| `context` | your app, `context=` | who asks: user id, language, plan |
| `config` | your app, `config=` | tags and metadata for tracing. Pass it on to a model call in the tool, so the call joins the same trace |
| `state` | the agent | the messages so far |
| `tool_call_id` | the model's tool call | a tool that returns a `Command` needs it for its own `ToolMessage` |
| `tools` | the agent | the list of all tools. A tool can list or call the others |
| `execution_info` | LangGraph | `run_id` for your logs (`None` without `run_id` in the config), `thread_id` (`None` without a checkpointer, lesson 15), `node_attempt` (2, 3, … on a retry) |
| `store` | `create_agent(store=...)` | long-term memory, lesson 16. `None` here |
| `server_info` | LangGraph Server | the assistant, the graph and the logged-in user. `None` when you run the script yourself |
| `stream_writer` | LangGraph | free text out, on `stream_mode="custom"` |
| `emit_output_delta()` | LangGraph | a part of the result out, on `stream_mode="tools"`, with the id of the tool call |

**Part 2** streams `["updates", "custom"]`, so the `stream_writer` lines arrive
while the tool works:

```
   0.4 s  model: call check_stock({'product': 'bike helmet'})
   0.4 s  progress: asking the warehouse in Brno ...
   1.4 s  progress: asking the warehouse in Praha ...
   2.4 s  progress: asking the warehouse in Ostrava ...
   3.4 s  progress: done - 12 pieces
   3.4 s  tools: 12 pieces of bike helmet in stock
   3.8 s  model: I have 12 pieces of bike helmet in stock.
```

**Part 3** adds `"tools"`. LangGraph sends `started` and `finished` for every
tool call by itself. The tool sends the parts with `emit_output_delta()`:

```
   0.3 s  model: call check_stock({'product': 'bike helmet'})
   0.3 s  [TMN1Ve5Da4C5UzlxlSrjfxAujYtVorPn] started  check_stock({'product': 'bike helmet'})
   1.3 s  [TMN1Ve5Da4C5UzlxlSrjfxAujYtVorPn] part     {'warehouse': 'Brno', 'pieces': 4}
   2.3 s  [TMN1Ve5Da4C5UzlxlSrjfxAujYtVorPn] part     {'warehouse': 'Praha', 'pieces': 7}
   3.3 s  [TMN1Ve5Da4C5UzlxlSrjfxAujYtVorPn] part     {'warehouse': 'Ostrava', 'pieces': 1}
   3.3 s  [TMN1Ve5Da4C5UzlxlSrjfxAujYtVorPn] finished 12 pieces of bike helmet in stock
   4.0 s  model: We have 12 pieces of bike helmet in stock.
```

(The `progress:` lines from `stream_writer` come in between. They are left
out here.) Every event carries the id of its tool call. So a UI can draw one
card per tool call, also when the model calls two tools at once. The
`stream_writer` text has no id.

With `invoke`, both senders do nothing, and the user waits 4 s in silence.

## Run

Same local model as lessons 01–30: `unsloth/gemma-4-E4B-it-qat-GGUF` in
Unsloth Studio on `http://localhost:8888/v1`, with `UNSLOTH_API_KEY` in `.env`
(see `.env.example`) or in your shell.

```bash
uv sync
uv run 1_context.py
uv run 2_dynamic_prompt.py
uv run 3_tool_runtime.py
```

## What to remember

- **Tool arguments come from the model, the context comes from your app.** If
  a value decides whose data a tool reads (user id, tenant, role), put it in
  the context, never in a tool argument.
- **Always pass `context=`.** Without it, `runtime.context` is `None`. Defaults
  in the dataclass do not help, because no dataclass is created.
- **A dict works too.** `context={"user_id": "jana"}` becomes `Context(...)`
  when the schema is a dataclass or a Pydantic model. That is what you send
  through an API.
- **The context is fixed for the whole run.** For data that changes during the
  run, use the state (lesson 15). For data that must outlive the run, use the
  store (lesson 16).
- **`@dynamic_prompt` runs before every model call**, not once per `invoke`.
  Keep it fast, because its time adds to every model call.
- **`stream_writer` needs `stream_mode="custom"`.** It is safe to leave in the
  tool: with `invoke` it does nothing. The same is true for
  `emit_output_delta()` and `stream_mode="tools"`.
- **`"tools"` alone is not live.** With `stream_mode=["updates", "tools"]`, all
  tool events arrive together after the tool ends. LangGraph 1.2.17 streams
  live only when `"custom"` or `"messages"` is also in the list (or with
  `subgraphs=True`). Part 3 keeps `"custom"` in for this reason.

## What we saw

Measured on 2026-10-24 with Gemma 4 E4B on this Mac, every script 3 times.

| Script | Time | Notes |
|---|---|---|
| `1_context.py` | 4.1–6.2 s | step 3 returned Jana's orders in 3 of 3 runs |
| `2_dynamic_prompt.py` | 3.4–6.0 s | right after the two prompt fixes below |
| `3_tool_runtime.py` | 12.3–12.4 s | 9 s of it is the `sleep` in the warehouses (3 parts). Re-measured on 2026-10-30 |

**Without a word about the tool, the model invented the date.** It answered
"Today's date is May 20, 2024" and never called `today`. With "For today's
date, call the today tool. Do not ask, just call it.", it called `today` for
every question, also for "What is a database index?". So step 1 also built the
prompt 2 times. "Call the today tool only when the user asks for the date."
fixed both: 3 of 3 runs were right.

**Small models are weak in small languages.** Jana first had Czech. 2 of 4
Czech answers had letters from other alphabets in the middle of a word ("знає",
"hلبové"). German was clean in 3 of 3 runs, so the script uses German.

**The tool sees 2 messages in the state:** the question and the model's tool
call. The tool result is not there yet, because the tool is still running.
