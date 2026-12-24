# 4 — A research team that produces a brief

Commission a competitive-intelligence brief and get back a real document with
real sources. Several agents, working in parallel, each with its own context.

```mermaid
flowchart TD
    S([START]) --> P["plan<br/><i>3 sub-questions</i>"]
    P -.->|Send| R1["researcher · Q1<br/><i>own context</i>"]
    P -.->|Send| R2["researcher · Q2<br/><i>own context</i>"]
    P -.->|Send| R3["researcher · Q3<br/><i>own context</i>"]
    R1 --> C
    R2 --> C
    R3 --> C{"critic<br/>anything missing?"}
    C -.->|"gaps · Send<br/>max 2 rounds"| RG["researcher · gap<br/><i>own context</i>"]
    RG --> C
    C -->|satisfied| W["writer"]
    W --> O[/"output/brief.md"/]
    O --> EN([END])
```

## Run

Needs the gateway from `../0_infra`. Uses DuckDuckGo, so no search API key.

```bash
uv sync
uv run main.py
uv run main.py "your research topic"
```

Takes a couple of minutes. Progress streams as it goes — a real run:

```
[  16.6s] plan:
           - What are the leading open-source AI agent frameworks...
           - What are the primary technical differentiators...
           - How does LangGraph's architecture compare...
[  55.5s] researcher done: What are the leading open-source AI agent frameworks
[  56.3s] researcher done: What are the primary technical differentiators
[  74.6s] researcher done: How does LangGraph's architecture compare
[  87.0s] critic: satisfied
[ 136.2s] writer: brief written
```

Three researchers landing within 20 seconds of each other after ~40s of work
each — that's the fan-out. Sequentially it would have been roughly three times
as long.

## What's worth stealing from here

**Sub-agents are for context, not tidiness.** This is the one thing in the
lesson that genuinely needs multiple agents. Each researcher runs its own loop
with its own message list; six searches at five results each is a lot of text,
and it stays *inside* that loop. The coordinator only ever sees 3–5 condensed
bullets per question. That's the difference between a research run that fits in
the window and one that dies halfway through.

**The routing is deterministic, and that's a recommendation.** The textbook
pattern is an LLM supervisor that decides who works next. It's the right answer
when the next step is genuinely unpredictable — and this isn't that: the
sequence is plan, research, check, write, always, and the only real decision is
one boolean ("is there a gap worth another round").

Handing that to a model buys nothing and costs the most valuable thing in the
system. A supervisor is a single point of failure that fails *silently*: when it
routes wrongly nothing errors, you get a brief with a section missing, and you
find out by reading it. On a local model it's also the least reliable component
you could pick. The course's `2_langgraph/6_agents/3_supervision` shows the
LLM-routed version; this is the argument for not reaching for it by default.

**The critic is the cheapest quality step in the chapter.** One extra model call
that reads the findings against the original brief and names what's missing.
It's worth having because the failure mode of a research pipeline isn't a wrong
answer — it's a *confident incomplete* one, and nothing else in the design is
looking for absence.

**Budget every loop.** `ModelCallLimitMiddleware(run_limit=6)` on each
researcher, `MAX_ROUNDS = 2` on the critic loop. Without them the failure isn't
an error, it's a run that takes twenty minutes and returns the same three URLs.

**Failures are values, not exceptions.** A search that gets rate-limited returns
its error *as text* so the agent can try different wording; a researcher that
dies records the failure as a finding so the critic can see the gap and ask
again. One dead branch must not take the brief with it.

**Stream the progress.** A research run takes minutes, and a process that prints
nothing for four minutes is indistinguishable from a hung one — which is the
most common reason people kill a working agent. `stream_mode="updates"` yields
`{node: result}` as each node finishes, which is what makes a parallel fan-out
legible.

## A caveat about the output

The brief is only as good as what DuckDuckGo surfaced, and a fair share of the
sources in a run like this are SEO content-marketing posts. The writer is
instructed to use *only* the findings and to report gaps rather than paper over
them, which is the right constraint — but "well-sourced" here means "the URL is
in the brief", not "the claim is true". Read it as a first draft that tells you
where to look, not as an answer.
