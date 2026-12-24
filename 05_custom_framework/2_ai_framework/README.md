# AI Agent Framework with MCP Integration

A small framework for building AI agents with three different architectures,
without an agent framework. It has two building blocks:

- **`LLMClient`** — the OpenAI SDK, pointed at the AI gateway (LiteLLM). It
  asks for a model **alias**, and the gateway decides which engine answers.
- **`MCPClient`** — `mcp.client.Client` from the official MCP SDK 2.x. It
  speaks MCP v2 (2026-07-28) to the tools server in [`../1_mcp`](../1_mcp).

## Architecture

```
2_ai_framework/
├── src/
│   ├── agents/         # ReActAgent, PlanExecuteAgent, WorkflowAgent
│   ├── clients/        # LLMClient (gateway) and MCPClient (MCP v2)
│   └── examples/       # Usage examples organized by agent type
│       ├── react/              # 7 ReAct agent examples
│       ├── plan_execute/       # 5 Plan-Execute agent examples
│       └── workflow/           # 7 Workflow agent examples
../1_mcp/               # MCP server providing the tools
```

```
agent ──► LLMClient ──► OpenAI SDK ──► AI gateway :24000 ──► Unsloth Studio (Gemma 4 26B A4B)
  │
  └─────► MCPClient ──► mcp.client.Client ──► 1_mcp :8002/mcp ──► calculator, web_search, files, python_repl, wolfram_alpha
```

## Setup

### 1. The AI gateway runs

The gateway is the `litellm/` folder of the `ai-gateway` repo
(`~/Projects/Github/lukaskellerstein/ai-gateway`), on `http://localhost:24000`.

```bash
cd ~/Projects/Github/lukaskellerstein/ai-gateway/litellm
podman compose up -d
curl -s http://localhost:24000/health/liveliness      # "I'm alive!"
```

The default alias `unsloth-gemma4-26b` is served by Unsloth Studio, so Unsloth
Studio must run too. With "Model auto-switch" on (Studio settings), the first
call loads the model if another one is loaded.

### 2. The MCP tools server runs

```bash
cd ../1_mcp
uv sync
uv run python server.py          # http://127.0.0.1:8002/mcp
```

### 3. Install this project

```bash
cd 2_ai_framework
uv sync
```

### 4. Configuration (optional)

Every setting has a default, so no `.env` is needed. Copy `.env.example` to
`.env` only to change one:

| Variable | Default | What it is |
|---|---|---|
| `LITELLM_BASE_URL` | `http://localhost:24000/v1` | the AI gateway |
| `LITELLM_API_KEY` | `sk-litellm-master` | the gateway's local master key |
| `MODEL_NAME` | `unsloth-gemma4-26b` | the alias every agent uses |
| `MCP_SERVER_URL` | `http://127.0.0.1:8002/mcp` | the tools server |

Two aliases serve the same Gemma 4 26B A4B weights:

| Alias | Thinking | Use it for |
|---|---|---|
| `unsloth-gemma4-26b` | on — the thoughts arrive in `reasoning_content` | the default. The ReAct agent prints them as "Assistant thinking" |
| `unsloth-gemma4-26b-fast` | off | faster runs |

The Tavily and Wolfram API keys belong to the MCP server (`../1_mcp/.env` or
the shell), not here.

## Available Agents

### 1. ReAct Agent

- **Pattern**: Reason → Act → Observe
- **Best for**: Exploratory tasks, research, iterative problem-solving

### 2. Plan-Execute Agent

- **Pattern**: Plan → Execute → Replan (if needed)
- **Best for**: Complex multi-step tasks, projects requiring structure

### 3. Workflow Agent

- **Pattern**: Follows predefined or dynamic workflows
- **Best for**: Repetitive tasks, process automation, conditional logic

## MCP Tools

All agents use tools through the MCP server, which provides:

- **calculator** - Mathematical calculations
- **web_search** - Web search using Tavily API
- **read_file** - Read file contents
- **write_file** - Write to files
- **list_files** - List directory contents
- **python_repl** - Execute Python code
- **wolfram_alpha** - Query Wolfram Alpha

Files the agents write land in `../1_mcp/workspace/`.

## Quick Start

```python
import asyncio
from src.agents import ReActAgent

async def main():
    # No model= : the agent uses MODEL_NAME, or unsloth-gemma4-26b
    agent = ReActAgent(name="Assistant")

    # Connect to the MCP server (MCPClient reads MCP_SERVER_URL)
    await agent.connect()
    try:
        result = await agent.execute("Search for Python tutorials and save a summary")
        print(f"Result: {result.result}")
    finally:
        await agent.disconnect()

asyncio.run(main())
```

Call `disconnect()` in the same event loop as `connect()`. The MCP client
closes its HTTP client there.

## Examples

Run any example from this folder:

```bash
# ReAct Agent Examples
uv run -m src.examples.react.circle_area_calculation
uv run -m src.examples.react.stock_market_analysis

# Plan-Execute Agent Examples
uv run -m src.examples.plan_execute.multi_file_data_processing
uv run -m src.examples.plan_execute.renewable_energy_market_research

# Workflow Agent Examples
uv run -m src.examples.workflow.simple_linear_workflow
uv run -m src.examples.workflow.data_science_workflow
```

Use another model for one run:

```bash
MODEL_NAME=unsloth-gemma4-26b-fast uv run -m src.examples.react.circle_area_calculation
```

## Agent Types Explained

### 1. ReAct Agent

- **Approach**: Thought-Action-Observation cycles
- **Best for**: Dynamic problem solving, exploration tasks
- **How it works**: Thinks about what to do, takes an action, observes the result, then repeats

### 2. Plan-Execute Agent

- **Approach**: Strategic planning with execution and replanning
- **Best for**: Complex projects, goal-oriented tasks
- **How it works**: Creates a plan, executes steps systematically, replans if failures occur

### 3. Workflow Agent

- **Approach**: Predefined workflows with conditional logic
- **Best for**: Repeated processes, business automation
- **How it works**: Follows predefined node graphs with branching and state management

## Notes for a local model

Three things in the code exist because the model is Gemma 4 26B, not a large
cloud model:

- **The ReAct system prompt has no `Reason:` / `Act:` / `Observe:` labels.**
  With them, Gemma writes the whole loop as text, with made-up tool results,
  and calls no tool.
- **Plans and dynamic workflows use structured output** (`call_structured`,
  Instructor in JSON mode). Gemma wraps plain JSON in ```` ```json ```` fences,
  and `json.loads()` fails on them.
- **The calculator reads `^` as power.** Gemma writes `5^2`. In Python `^` is
  XOR, so `5^2` is 7.

## Example Output

When you run the examples, you'll see:

- Step-by-step reasoning for each agent
- Actions taken and their results
- Generated files with calculation results

## Educational Value

This project demonstrates:

- Different agent architecture patterns
- OpenAI API integration through an AI gateway
- Tool/action abstraction with MCP
- Various reasoning paradigms (reactive vs. planning)
- State management approaches
- Real-world implementation trade-offs

Each agent type showcases different approaches to autonomous task execution, providing practical insights into AI agent design decisions without the complexity of existing frameworks.
