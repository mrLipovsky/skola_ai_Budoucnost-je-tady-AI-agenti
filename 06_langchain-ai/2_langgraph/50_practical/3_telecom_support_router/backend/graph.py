"""Telecom - a support desk with a router and three specialist agents, as a LangGraph graph.

                 ┌─ billing ─┐   (a LangChain agent: invoice, roaming, credit)
    router ──────┼─ tech ────┼── check ── END   (the reply must match the CRM -
    (the model   ├─ sales ───┘     │             else back to the team, once)
     picks one)  │      ▲──────────┘
                 └─ human ── staff ── END       (human: a ticket, plain code. staff: interrupt -
    START ── with a person ──┘                   a PERSON answers from the staff inbox)

    In a hand-over every next message goes straight to staff, until staff closes it.

- every customer message goes through the router again: one chat can move
  from billing to tech to sales, with ONE shared memory (the checkpointer)
- each specialist sees only its own tools - billing cannot reset a line
- who the customer is comes from the login (config), never from the model
- the rules with money are code (tools.py): the credit limit, the roaming price,
  the cheapest plan
- check: the model once said "I have applied a 10 EUR credit" and called no
  tool. A reply may only promise a credit that a tool really gave in this turn
- staff: interrupt() saves the run in the checkpointer and stops it. The staff
  inbox (server.py) lists the waiting chats; a reply is Command(resume=...)

One graph, two doors: main.py (the terminal) and server.py (the web UI).
Only the checkpointer differs.
"""

import json
import os
import re
from typing import Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field

import crm
import tools

load_dotenv()

# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a container, the environment sets these (see ../k8s/backend.yaml)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
    timeout=120,  # a dropped connection must fail, not hang for the default 10 minutes
    max_retries=1,
)

STYLE = (f"Today is {tools.TODAY}. Talk to the customer directly, in 1-3 short sentences. Use your tools - "
         "never guess a number. You already know who is logged in: never ask for a name or a phone number.")
DEPARTMENTS = {
    "billing": create_agent(llm, tools.BILLING, system_prompt=(
        "You are the billing team of Snezka Mobile, a Czech mobile operator. Explain invoices line by line. "
        "Data in the EU/EEA is free like at home; Switzerland is not in the EU/EEA. Only when the customer asks "
        f"for help with a charge, you may give a goodwill credit of at most {tools.CREDIT_LIMIT_EUR} EUR, once. "
        + STYLE)),
    "tech": create_agent(llm, tools.TECH, system_prompt=(
        "You are the technical support of Snezka Mobile. First check for an outage, then the customer's line. "
        "Reset the data profile only when line_status says it is corrupted. " + STYLE)),
    "sales": create_agent(llm, tools.SALES, system_prompt=(
        "You are the sales team of Snezka Mobile. Recommend the plan from best_plan and tell its verdict. "
        "Change the plan only after the customer clearly said yes. " + STYLE)),
}


class Route(BaseModel):
    department: Literal["billing", "tech", "sales", "human"] = Field(
        description="billing = invoices, prices, roaming charges, refunds, credits; "
                    "tech = no signal, no data, calls fail, the phone or the SIM; "
                    "sales = plans, upgrades, cheaper options, new services; "
                    "human = ONLY when the customer asks for a person by name ('a person', 'a human', 'someone') "
                    "or wants to cancel the contract. 'Can you do anything?' is NOT human - it goes to the team "
                    "of the topic")
    reason: str = Field(description="A few words: why this department")


router_model = llm.with_structured_output(Route, method="function_calling")


class SupportState(MessagesState):
    department: str  # who handles the newest message
    reason: str
    retry: str  # a note from check for the team's second try - empty if the reply was fine
    attempts: int
    with_person: bool  # True from the hand-over until staff closes it: the messages go to staff, not the router
    ticket: str


def router(state: SupportState) -> dict:
    # the last few turns as plain text: enough to understand "can you do anything about it?"
    recent = [m for m in state["messages"] if isinstance(m, HumanMessage) or (isinstance(m, AIMessage) and m.text)]
    transcript = "\n".join(f"{'CUSTOMER' if isinstance(m, HumanMessage) else 'AGENT'}: {m.text}" for m in recent[-6:])
    route = router_model.invoke([
        ("system", "You route messages at a mobile operator's support desk. Pick the department for the "
                   "LAST customer message. Earlier turns only help to understand it."),
        ("user", transcript),
    ])
    return {"department": route.department, "reason": route.reason, "retry": "", "attempts": 0}


def specialist(name: str):
    agent = DEPARTMENTS[name]

    def node(state: SupportState, config: RunnableConfig) -> dict:
        messages = state["messages"]
        if state.get("retry"):
            messages = [*messages, HumanMessage(state["retry"])]  # only for this call - not saved in the chat
        result = agent.invoke({"messages": messages}, config)  # the same config: customer_id goes along
        new = result["messages"][len(messages):]
        for message in new:
            if isinstance(message, AIMessage):
                message.name = name  # the UI shows which team answered
        return {"messages": new, "retry": ""}

    node.__name__ = name
    return node


# "I have applied a 10 EUR credit", "a credit was added" - a promise of money
CREDIT_PROMISE = re.compile(r"credit[^.]*\b(applied|added|issued)\b|\b(applied|added|issued)\b[^.]*credit", re.I)


def credited_in_this_turn(messages: list) -> bool:
    """Did credit_account really give a credit since the customer's last message?"""
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return False
        if isinstance(message, ToolMessage) and message.name == "credit_account":
            try:
                if json.loads(message.text).get("credited"):
                    return True
            except ValueError:
                pass
    return False


def check(state: SupportState, config: RunnableConfig) -> dict:
    """The reply may only promise a credit that was really given in this turn. Plain code, no model.

    Not "the CRM has any credit": a credit from last week must not cover a new promise."""
    reply = state["messages"][-1]
    customer_id = config["configurable"]["customer_id"]
    if not CREDIT_PROMISE.search(reply.text) or credited_in_this_turn(state["messages"]):
        return {"retry": ""}
    if state["attempts"] == 0:  # take the reply back, and let the team try once more
        return {"messages": [RemoveMessage(id=reply.id)], "attempts": 1,
                "retry": "CHECK: you told the customer that a credit was applied, but you did not call "
                         "credit_account. Call the tool now, or do not say it."}
    ticket = crm.record(customer_id, "ticket", {"request": "goodwill credit", "reason": "the agent could not add it"})
    return {"retry": "", "messages": [RemoveMessage(id=reply.id), AIMessage(name=reply.name, content=(
        f"Sorry, I could not add the credit myself. A colleague will check it: ticket {ticket}."))]}


def human(state: SupportState, config: RunnableConfig) -> dict:
    """The hand-over: a ticket, and from now on the chat is with a person. Plain code, no model.

    Its own node, not part of staff: a run that is resumed starts the waiting node AGAIN
    from its first line - in staff, the ticket would be written twice."""
    customer_id = config["configurable"]["customer_id"]
    last = next(m.text for m in reversed(state["messages"]) if isinstance(m, HumanMessage))
    ticket = crm.record(customer_id, "ticket", {"request": last, "reason": state["reason"]})
    return {"with_person": True, "ticket": ticket, "messages": [AIMessage(name="human", content=(
        f"I have passed this to a colleague: ticket {ticket}. They will answer you here in this chat."))]}


def staff(state: SupportState) -> dict:
    """A person answers. The run stops at interrupt() and is saved in the checkpointer - for minutes
    or for days, no pod waits. Command(resume={"text", "close"}) from the staff inbox goes on HERE."""
    answer = interrupt({"ticket": state["ticket"], "reason": state["reason"]})
    reply = AIMessage(name="staff", content=answer["text"])
    return {"messages": [reply], "with_person": not answer.get("close")}  # close: back to the router


def build_graph(checkpointer):
    graph = StateGraph(SupportState)
    graph.add_node(router)
    for name in DEPARTMENTS:
        graph.add_node(name, specialist(name))
        graph.add_edge(name, "check")
    graph.add_node(check)
    graph.add_node(human)
    graph.add_node(staff)
    # in a hand-over the customer talks to the person: no router, no team
    graph.add_conditional_edges(START, lambda state: "staff" if state.get("with_person") else "router",
                                ["router", "staff"])
    graph.add_conditional_edges("router", lambda state: state["department"], [*DEPARTMENTS, "human"])
    # a note from check = back to the same team; no note = the reply goes to the customer
    graph.add_conditional_edges("check", lambda state: state["department"] if state["retry"] else END,
                                [*DEPARTMENTS, END])
    graph.add_edge("human", "staff")
    graph.add_edge("staff", END)
    return graph.compile(checkpointer=checkpointer)
