# AI Agent with memory

`3.1.1 OpenAI.json`: Chat Trigger → **AI Agent** with two sub-nodes:

- **OpenAI Chat Model** (`gpt-6-luna`)
- **Simple Memory** (window buffer): the last 10 messages of the chat session

Try: "Hi, my name is Lukas." Then: "What is my name?"

To use another provider, replace only the model sub-node. The table of model
nodes is in `../../2-llm-chains/1-simple-chains/README.md`.
