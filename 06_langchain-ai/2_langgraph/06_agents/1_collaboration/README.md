For this project, start the Code-interpretor MCP server first.
`uv run /home/lukas/Projects/Github/lukaskellerstein/ai/9_MCP/10_MY_Code_interpreter/2_local/http/mcp_python_server.py`

`uv run main.py` - three agents (researcher, coder, reviewer) on one message list. Each agent ends its reply with `NEXT: <teammate>`, and one router reads that line. Only the reviewer can end the work. The graph is in `graph.png`.
