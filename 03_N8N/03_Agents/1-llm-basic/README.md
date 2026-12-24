The **OpenAI** app node calls the model directly ("Message a model"). No chain, no
memory, no tools.

n8n 2.45 has app nodes like this for more vendors: Anthropic, Google Gemini,
Ollama, Microsoft, Alibaba Cloud, Databricks, MiniMax and Moonshot.

For any other model, use a **Basic LLM Chain** with a chat model sub-node
(`../2-llm-chains`).

`gpt-6-luna` is a reasoning model: do not set **Temperature**, it rejects it.
