# 6 — Human in the loop

`interrupt_on={"write_file": True}` makes the graph **pause before** every
`write_file` call. Requirements and flow:

1. A **checkpointer** (`InMemorySaver`) + a `thread_id` — the paused state
   must survive between `invoke` calls.
2. The first `invoke` returns with `result["__interrupt__"]`; its
   `action_requests` show the tool name + args the agent wants to run.
3. A human decides, and the graph is resumed **on the same thread** with
   `Command(resume={"decisions": [...]})` — one decision per pending action:
   `approve`, `reject`, `edit` (change the args) or `respond`. A reject can
   carry a `message` — the model gets it as the tool result.
4. **A rejected agent can try again.** Every new `write_file` pauses the graph
   again, so `main.py` keeps asking while the result has `__interrupt__`.
   Gemma 4 26B did that in 3 of 3 reject runs: it tried once more with
   `note.txt` instead of `/note.txt`, and only after the second reject it
   answered.

Run it twice — approve once (`y`, the file appears in state) and reject once
(`n`, and `n` again if it asks again — the agent is told the call was denied
and reacts to it).

## Run

```bash
uv run main.py
```
