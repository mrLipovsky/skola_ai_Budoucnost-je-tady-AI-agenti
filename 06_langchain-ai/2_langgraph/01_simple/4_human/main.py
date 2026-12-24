from typing import Literal
from dotenv import load_dotenv, find_dotenv
from typing_extensions import TypedDict
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph
from langgraph.types import Command, interrupt
from visualizer import visualize
from langgraph.graph import START, END

_ = load_dotenv(find_dotenv())  # read local .env file

# Model
llm = ChatOpenAI(model="gpt-5.4-nano")

# ---------------------------
# Define the graph
# ---------------------------


# State
class State(TypedDict):
    theme: str
    jokeText: str
    storyText: str


# Joke node
def JokeNode(state: State):
    messages = [
        {"role": "system", "content": "You are a hilarious person!"},
        {"role": "user", "content": f"Generate a joke on theme: {state['theme']}"},
    ]
    response = llm.invoke(messages)
    return {"jokeText": response}


# Story node
def StoryNode(state: State):
    messages = [
        {"role": "system", "content": "You are a storyteller!"},
        {
            "role": "user",
            "content": f"Generate a story for this joke: {state['jokeText'].content}",
        },
    ]
    response = llm.invoke(messages)
    return {"storyText": response}


# Human node - the graph STOPS here and waits for a person
def HumanNode(state: State) -> Command[Literal["joke", "story"]]:
    # interrupt() saves the run in the checkpointer and ends the call.
    # Command(resume=...) brings the answer back, and the node runs again from the top
    answer = interrupt({"question": "Here is a joke, do you like it?", "joke": state["jokeText"].content})
    # Command(goto=...) - the node itself picks the next node
    return Command(goto="story" if answer == "yes" else "joke")


# Build the graph
builder = StateGraph(State)
builder.add_node("joke", JokeNode)
builder.add_node("human", HumanNode)
builder.add_node("story", StoryNode)

builder.add_edge(START, "joke")
builder.add_edge("joke", "human")
builder.add_edge("story", END)


# Graph object - interrupt() needs a checkpointer to save the run
graph = builder.compile(checkpointer=InMemorySaver())

# Visualize the graph
visualize(graph, "graph.png")


# ---------------------------
# Run the graph
# ---------------------------
config = {"configurable": {"thread_id": "1"}}  # one run = one thread
theme = "space"
payload = {"theme": theme}
while True:
    graph.invoke(payload, config)
    state = graph.get_state(config)
    if not state.interrupts:
        break
    request = state.interrupts[0].value
    print(request["question"])
    print("--------------------------------")
    print(request["joke"])
    print("--------------------------------")
    payload = Command(resume=input("Answer: "))  # the run goes on from HumanNode

print(state.values["storyText"].content)
