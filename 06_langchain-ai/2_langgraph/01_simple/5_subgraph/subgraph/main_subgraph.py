from pathlib import Path
from langgraph.graph import StateGraph
from visualizer import visualize
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langgraph.graph import START, END
from langchain_qdrant import QdrantVectorStore
from state import State


# ---------------------------
# Local models via LM Studio (http://localhost:1234/v1, OpenAI-compatible API)
# ---------------------------

# Chat model - gemma 4 (e4b) running locally in LM Studio
llm = ChatOpenAI(
    model="google/gemma-4-e4b",
    base_url="http://localhost:1234/v1",
    api_key="lmstudio",  # LM Studio does not require a real API key
)

# Embedding model - nomic-embed-text running locally in LM Studio.
# check_embedding_ctx_length=False -> send raw strings instead of tiktoken token ids.
embeddings = OpenAIEmbeddings(
    model="text-embedding-nomic-embed-text-v1.5",
    base_url="http://localhost:1234/v1",
    api_key="lmstudio",
    check_embedding_ctx_length=False,
)


# Load the local (embedded) Qdrant vector store built by ingest.py.
# Path is resolved relative to THIS file so it works no matter the working directory
# (the parent graph runs from the lesson root, not from subgraph/).
QDRANT_PATH = str(Path(__file__).parent / "qdrant_db")
COLLECTION = "helix_kb"

vector_store = QdrantVectorStore.from_existing_collection(
    embedding=embeddings,
    path=QDRANT_PATH,
    collection_name=COLLECTION,
)


# ---------------------------
# Define the graph
# ---------------------------


# Prepare query node
def PrepareQueryNode(state: State):
    print("PrepareQueryNode")
    print(state)

    messages = [
        {"role": "system", "content": "Improve the user query, so it can be used for a query in vector DB. Return only the improved query text."},
        {"role": "user", "content": f"User question: {state['question']}"},
    ]
    response = llm.invoke(messages)
    return {"query": response.content}

# DB Call node
def GetDataFromDBNode(state: State):
    print("GetDataFromDBNode")
    print(state)

    docs = vector_store.similarity_search(state["query"])

    return {"docs": docs}

# Format answer node (LLM call)
def FormatAnswerNode(state: State):
    print("FormatAnswerNode")
    print(state)

    messages = [
        {"role": "system", "content": "You are an AI assistant. Using ONLY the provided context, extract and state every fact that is relevant to the question (e.g. specific numbers/specs). Do not use outside knowledge and do not invent facts. If the context has no relevant facts at all, say you don't know."},
        {"role": "user", "content": f"""
                     Question:
                     ===
                     {state['question']}
                     ===

                     Context:
                     ===
                     {state['docs']}
                     ===
                     """},
    ]
    response = llm.invoke(messages)
    return {"answer": response.content}  # the text, not the whole AIMessage

# Log node
def LogNode(state: State):
    print("LogNode")
    print(state)
    return state

# Build the graph
builder = StateGraph(State)
builder.add_node("prepareQuery", PrepareQueryNode)
builder.add_node("calldb", GetDataFromDBNode)
builder.add_node("formatAnswer", FormatAnswerNode)
builder.add_node("log", LogNode)

builder.add_edge(START, "prepareQuery")
builder.add_edge("prepareQuery", "calldb")
builder.add_edge("calldb", "formatAnswer")
builder.add_edge("formatAnswer", "log")
builder.add_edge("log", END)

# Graph object
my_subgraph = builder.compile()

# Visualize the graph
visualize(my_subgraph, "subgraph.png")
