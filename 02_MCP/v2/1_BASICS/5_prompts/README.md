# 1.5 — Prompts

Prompts are parameterised message templates the **user** picks — a slash
command, a menu entry. Contrast with tools, which the **model** picks.

📖 https://gofastmcp.com/servers/prompts
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/prompts

## Run

```bash
cd 3_lowlevel && uv sync && uv run python client.py
```

```
- review_book(title, tone): Draft a book review.
- compare_books(first, second): Compare two books.

rendered:
  [user] Write a enthusiastic review of the book 'Dune'. Three paragraphs.
```

## Notice

- A prompt returns **messages**, not a string result. Returning a plain `str`
  is shorthand for one `user` message.
- Default values (`tone: str = "neutral"`) become `required: false` arguments.
- Many clients only support tools — chapter 2.3 shows how to expose prompts
  *as* tools for them.

See [`COMPARISON.md`](./COMPARISON.md).
