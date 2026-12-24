# Your own LangChain and LangGraph agent in LangFlow

The LangFlow counterpart of n8n `03_Agents/5-custom-agents` and of the
lessons in [`06_langchain-ai`](../../../06_langchain-ai). A **custom component**
is a Python class, so it can run any LangChain or LangGraph code.

| Flow | Custom component | Same idea as |
| --- | --- | --- |
| `4.1 LangChain create_agent` | **LangChain Agent (create_agent)**: `create_agent(model, tools, system_prompt)` | `06_langchain-ai/1_langchain/11_agent_custom_tools` |
| `4.2 LangGraph StateGraph` | **LangGraph: ReAct graph**: a `StateGraph` with a `chatbot` node, a `tools` node and a conditional edge | `06_langchain-ai/2_langgraph/05_agent/0_react_manual` |

Both flows have the same shape:

```
Chat Input ───────────────────────┐
Language Model (gpt-6-luna) ─ Model ──► custom component ──► Chat Output
Wikipedia (Tool Mode) ─ Toolset ──┘
```

Try: `What weekday was 1989-11-17, how many days ago was that, and what happened in Prague on that day?`

4.2 adds the path through the graph to the answer:

```
Graph path: START -> chatbot -> tools -> chatbot -> tools -> chatbot -> END
```

The component also sets its status (`self.status`) to the graph as a Mermaid
diagram (`graph.get_graph().draw_mermaid()`), so after a run you can see the
graph in the canvas.

## LangFlow components are LangChain objects

This is why your own code fits in so easily:

| LangFlow output | Type in the canvas | Python object you get |
| --- | --- | --- |
| `Language Model` → **Model** (`model_output`) | `LanguageModel` | a LangChain chat model, here `ChatOpenAI` |
| any component with **Tool Mode** → **Toolset** | `Tool` | a list of LangChain `BaseTool` |

So the custom component declares two handle inputs and hands them straight to
LangChain:

```python
HandleInput(name="model", input_types=["LanguageModel"]),
HandleInput(name="tools", input_types=["Tool"], is_list=True),
...
tools = [get_today, get_weekday, days_between, *(self.tools or [])]
agent = create_agent(without_temperature(self.model), tools=tools, system_prompt=self.system_prompt)
```

The API key never appears in the code: the `Language Model` component reads
the `OPENAI_API_KEY` global variable. Tools can come from both sides: three
`@tool` functions are written in the component, and Wikipedia is a LangFlow
component.

## What is already inside LangFlow

You do not need a custom component for a normal agent:

| LangFlow component | LangChain inside |
| --- | --- |
| **Agent** (the default agent) | LangChain 1.x `create_agent`, which runs on LangGraph |
| **Tool Calling Agent**, **OpenAI Tools Agent**, **SQLAgent**, **CSV Agent** (category *LangChain*) | the old API from `langchain_classic`: `create_tool_calling_agent` + `AgentExecutor` |
| **Runnable Executor** (beta) | runs any LangChain `Runnable` |

There is no LangGraph component. For your own graph, write a custom component
(4.2).

The image has `langchain` 1.3.14, `langchain-core` 1.5.1, `langchain-classic`
1.0.8 and `langgraph` 1.2.14 (LangFlow 1.13.0). The `06_langchain-ai`
lessons use `langchain>=1.4.7`. `create_agent`, `@tool` and `StateGraph`
work the same in both.

## Traps

- **`temperature` and gpt-6-luna.** The `Language Model` component gives out a
  `ChatOpenAI` with the slider's `temperature=0.1`. `gpt-6-luna` rejects it
  (`Unsupported parameter: 'temperature'`). LangFlow removes it only inside its
  own components, so the custom code does it: `without_temperature(model)`.
- **No custom `State` class with `Annotated[...]`.** LangGraph reads the type
  hints of the state class, and inside a LangFlow custom component that fails
  with `name 'Annotated' is not defined`. Use `MessagesState` (it is
  `messages: Annotated[list, add_messages]`), as 4.2 does.
- **No memory.** Each run starts with an empty message list. For memory, use
  the built-in **Agent** (`../3-ai-agents/AI Agent - Memory`), or add a LangGraph
  checkpointer to your own graph.
- **Deep Agents does not fit (yet).** Every recent `deepagents` release needs
  `langchain-core` 1.6 or newer, and LangFlow 1.13 ships 1.5.1. Installing it
  would upgrade LangChain under LangFlow. For a Deep Agent, write it outside
  LangFlow (`06_langchain-ai/3_deepagents`), expose it as an MCP server, and
  call it from LangFlow with **MCP Tools** (`../3-ai-agents/AI Agent - MCP`).
