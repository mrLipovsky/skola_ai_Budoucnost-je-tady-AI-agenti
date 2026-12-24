from langchain_openai import ChatOpenAI
from langchain.tools import tool


# Tools = possible hand-offs
@tool("transfer_to_researcher", description="Ask the researcher for help.")
def transfer_to_researcher():
    """Transfer the task to the researcher."""
    return {"next": "researcher"}


@tool("transfer_to_coder", description="Ask the coder for help.")
def transfer_to_coder():
    """Transfer the task to the coder."""
    return {"next": "coder"}


# tool_choice="required" forces a tool call - so "we are done" must be a tool too,
# else the supervisor can never stop
@tool("finish", description="The user's request is fully done. End the conversation.")
def finish():
    """End the conversation."""
    return {"next": "__end__"}


tools = [transfer_to_researcher, transfer_to_coder, finish]


# model
llm = ChatOpenAI(model="gpt-5.4-nano", temperature=0)

llm_with_tools = llm.bind_tools(tools, tool_choice="required")


# Prompt
members = ["researcher", "coder"]
system_prompt = (
    "You are a supervisor tasked with managing a conversation between the"
    " following workers:  {members}. Given the following user request,"
    " respond with the worker to act next. Each worker will perform a"
    " task and respond with their results and status. When finished,"
    " call the finish tool."
)

system_message = {"role": "system", "content": system_prompt.format(members=", ".join(members))}

# goes AFTER the conversation (see graph.py)
routing_question = {
    "role": "user",
    "content": "Given the conversation above, who should act next?"
    " Or are we done? Select one of: {members}, or call finish".format(
        members=", ".join(members)
    ),
}
