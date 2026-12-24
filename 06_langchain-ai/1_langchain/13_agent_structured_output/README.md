# 13 · Agent with structured output

Lesson 04 gave a **model** a schema: `llm.with_structured_output(Movies)`.
This lesson gives an **agent** a schema: the agent runs its tools first, and
its final answer comes back as a Pydantic object, not as text.

```python
agent = create_agent(llm, tools=[...], response_format=StockReport)

res = agent.invoke(...)
res["structured_response"]   # a StockReport object
res["messages"]              # the whole loop, as before
```

It is the agent of lesson 11 (the same two yfinance tools) plus one argument.

## Files

| File | What |
|---|---|
| `main.py` | `StockReport` + `create_agent(..., response_format=StockReport)` |
| `main-strategies.py` | `ToolStrategy` and `ProviderStrategy` side by side |
| `tools.py` | `get_stock_price`, `get_dividend_date` from lesson 11; the date is converted in code |

## Run

```bash
uv sync
uv run main.py
uv run main-strategies.py           # A and B
uv run main-strategies.py --fail    # also C - see below
```

Output of `main.py` (real run, 2026-10-23):

```
---- Tool calls ----
get_stock_price({'ticker': 'MSFT'})
get_dividend_date({'ticker': 'MSFT'})
StockReport({'currency': 'USD', 'current_price': 521.08, 'next_dividend_date': '2026-12-10', ...})

---- Structured response ----
<class '__main__.StockReport'>
{
  "ticker": "MSFT",
  "current_price": 521.08,
  "currency": "USD",
  "next_dividend_date": "2026-12-10",
  "summary": "Microsoft is currently trading at 521.08 USD and has its next dividend scheduled for December 10, 2026."
}
```

The last "tool call" is `StockReport`. That is the answer.

## Two strategies

`response_format` takes a schema (Pydantic model, dataclass, `TypedDict` or a
JSON-schema dict) or a strategy object:

| | `ToolStrategy(Schema)` | `ProviderStrategy(Schema)` |
|---|---|---|
| How | The schema becomes one more tool. The model "calls" it with the answer. | The server's own JSON mode (`response_format=json_schema`). |
| Works with | any model that can call tools | servers with native structured output |
| A wrong answer | `handle_errors=True` (default) sends the validation error back, and the model tries again | an error |
| Together with tools | yes | depends on the server |

With a plain schema (`response_format=StockReport`) LangChain picks one. It
uses `ProviderStrategy` when the model's profile says it supports structured
output, or when the model name is a known one (some GPT, Claude and Grok models).
`unsloth/gemma-4-E4B-it-qat-GGUF` is neither, so here it is **`ToolStrategy`**.

## What we saw on Gemma 4 E4B (Unsloth Studio)

Measured on 2026-10-23, `main-strategies.py`:

| Run | Result |
|---|---|
| **A** `ToolStrategy` + the price tool | `Price(ticker='MSFT', price=521.08, currency='USD')` — the live price |
| **B** `ProviderStrategy`, no tools | `price=427.78`, then `449.68` in the next run; `0.0` with no system prompt. **Valid JSON, invented number.** |
| **C** `ProviderStrategy` + the price tool | `StructuredOutputValidationError: Native structured output expected valid JSON for Price, but parsing failed` |

- **B** is the main lesson: a schema makes the answer **valid**, not **true**.
  Live facts need a tool.
- **C**: the model answers with a tool call, the JSON mode expects JSON. On
  this server native JSON mode and tools do not mix. After the error the
  server kept working on the failed request: the next request took 63 s
  instead of 2–15 s. That is why C is behind `--fail`.
- **The answer tool needs a name in the prompt.** With no system prompt, the
  model called `get_stock_price` again and again and never `Price`, until
  `recursion_limit` stopped it (2 of 2 runs with no system prompt, 1 of 3 with
  a plain one). With "When you have the data, give your final answer by
  calling the Price tool" it was right in 5 of 5 runs.
- Use **required** fields with a `description` that says where the value
  comes from ("The price from get_stock_price"). An optional field is one the
  model can skip. Lesson 50 shows this on a real repair order.

## Next

Lesson 50 (`50_practical`) uses `response_format` in a real job twice: a car
dealer's `RepairOrder` and a bank's `TriageReport`.
