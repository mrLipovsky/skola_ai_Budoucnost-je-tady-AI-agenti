import asyncio
import os

from dotenv import load_dotenv
load_dotenv()

from agent_framework import tool
from agent_framework.openai import OpenAIChatCompletionClient
from openai import OpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct


"""
Sample: RAG with Qdrant Vector Database

Demonstrates Retrieval Augmented Generation (RAG) using:
- Qdrant as the vector database (in-memory, inside this process - no server)
- nomic-embed-text-v1.5 for embeddings, served by LM Studio on localhost:1234
- Gemma 4 26B for the agent, served by Unsloth Studio on localhost:8888
- An agent with a search tool that queries Qdrant

Why two local servers? Unsloth holds ONE model at a time, for chat and
embeddings together. Embeddings on Unsloth would unload the 26B on every
search and load it back for the answer.

The script:
1. Creates a collection in Qdrant with sample knowledge base articles
2. Generates embeddings and upserts them
3. Defines a search tool using @tool
4. Creates an agent that uses the search tool to answer questions
"""

COLLECTION_NAME = "knowledge_base"
EMBEDDING_MODEL = "text-embedding-nomic-embed-text-v1.5"
EMBEDDING_DIM = 768

# Sample knowledge base articles
ARTICLES = [
    {
        "id": 1,
        "title": "Return Policy",
        "category": "policies",
        "content": (
            "Customers may return any item within 30 days of delivery. "
            "Items should be unused and include original packaging. "
            "Refunds are issued to the original payment method within 5 business days of inspection."
        ),
    },
    {
        "id": 2,
        "title": "Shipping Information",
        "category": "logistics",
        "content": (
            "Standard shipping takes 5-7 business days. Express shipping is available for an additional $15 "
            "and delivers within 2-3 business days. Free shipping on orders over $75. "
            "International shipping is available to select countries."
        ),
    },
    {
        "id": 3,
        "title": "Warranty Coverage",
        "category": "policies",
        "content": (
            "All products come with a 1-year manufacturer warranty covering defects in materials and workmanship. "
            "Extended warranty plans are available for purchase. "
            "Warranty does not cover normal wear and tear or damage from misuse."
        ),
    },
    {
        "id": 4,
        "title": "Smart Coffee Grinder Pro",
        "category": "products",
        "content": (
            "The Smart Coffee Grinder Pro features an auto-sensing grind adjustment that detects bean density "
            "and adjusts grind size automatically. It has 40 grind settings, a 12oz bean hopper, "
            "and connects to your phone via Bluetooth for custom profiles. Price: $249."
        ),
    },
    {
        "id": 5,
        "title": "Outdoor Adventure Tent",
        "category": "products",
        "content": (
            "The Outdoor Adventure Tent is a 4-person, 3-season tent with a waterproof rating of 3000mm. "
            "It features a quick-pitch design (setup in under 5 minutes), two vestibules for gear storage, "
            "and weighs only 6.5 lbs. Ideal for backpacking and car camping. Price: $189."
        ),
    },
    {
        "id": 6,
        "title": "Customer Loyalty Program",
        "category": "programs",
        "content": (
            "Join our loyalty program to earn 1 point per dollar spent. "
            "100 points can be redeemed for a $5 discount. Members get early access to sales, "
            "free birthday gifts, and exclusive member-only pricing on select items."
        ),
    },
    {
        "id": 7,
        "title": "Payment Methods",
        "category": "policies",
        "content": (
            "We accept Visa, Mastercard, American Express, Discover, PayPal, Apple Pay, and Google Pay. "
            "Gift cards are also accepted. For orders over $200, we offer 4 interest-free installments "
            "through our buy-now-pay-later partner."
        ),
    },
    {
        "id": 8,
        "title": "Size Exchange Policy",
        "category": "policies",
        "content": (
            "If your item doesn't fit, you can exchange it for a different size within 60 days at no extra cost. "
            "Simply initiate an exchange online and we'll send you a prepaid return label. "
            "The new size ships as soon as we receive your return."
        ),
    },
]


def setup_qdrant(openai_client: OpenAI, qdrant_client: QdrantClient) -> None:
    """Create Qdrant collection and upsert sample articles with embeddings."""

    # Recreate collection
    if qdrant_client.collection_exists(COLLECTION_NAME):
        qdrant_client.delete_collection(COLLECTION_NAME)

    qdrant_client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
    )

    # Generate embeddings for all articles
    texts = [f"{a['title']}: {a['content']}" for a in ARTICLES]
    response = openai_client.embeddings.create(input=texts, model=EMBEDDING_MODEL)

    # Upsert points
    points = [
        PointStruct(
            id=article["id"],
            vector=response.data[i].embedding,
            payload={
                "title": article["title"],
                "category": article["category"],
                "content": article["content"],
            },
        )
        for i, article in enumerate(ARTICLES)
    ]
    qdrant_client.upsert(collection_name=COLLECTION_NAME, points=points)
    print(f"Inserted {len(points)} articles into Qdrant collection '{COLLECTION_NAME}'")


# Global clients (initialized in main)
_openai_client: OpenAI | None = None
_qdrant_client: QdrantClient | None = None


@tool(description="Search the knowledge base for relevant articles. Use this to find information about products, policies, shipping, returns, and other topics.")
def search_knowledge_base(query: str, top_k: int = 3) -> str:
    """Search Qdrant for articles matching the query.

    Args:
        query: The search query to find relevant information.
        top_k: Number of results to return (default 3).
    """
    # Generate embedding for the query
    response = _openai_client.embeddings.create(input=query, model=EMBEDDING_MODEL)
    query_vector = response.data[0].embedding

    # Search Qdrant
    results = _qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=top_k,
    )

    if not results.points:
        return "No relevant articles found."

    # Format results
    formatted = []
    for point in results.points:
        payload = point.payload
        formatted.append(
            f"[{payload['category'].upper()}] {payload['title']} (relevance: {point.score:.2f})\n"
            f"{payload['content']}"
        )

    return "\n\n---\n\n".join(formatted)


async def main() -> None:
    global _openai_client, _qdrant_client

    # Initialize clients
    # Embeddings - LM Studio exposes an OpenAI-compatible server too
    _openai_client = OpenAI(
        base_url="http://localhost:1234/v1",
        api_key="lmstudio",  # just a placeholder, LM Studio does not check it
    )
    # ":memory:" = Qdrant inside this process. The collection is rebuilt on every
    # run anyway, so it needs no server and no folder on disk.
    _qdrant_client = QdrantClient(":memory:")

    # Setup: create collection and insert sample data
    print("Setting up Qdrant knowledge base...")
    setup_qdrant(_openai_client, _qdrant_client)
    print()

    # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    model = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    )

    # Create agent with the search tool
    agent = model.as_agent(
        name="SupportAgent",
        instructions=(
            "You are a helpful support specialist for Contoso Outdoors. "
            "Always use the search_knowledge_base tool to find relevant information before answering questions. "
            "Cite the source article title when providing information. "
            "If the search doesn't return relevant results, say so honestly."
        ),
        tools=[search_knowledge_base],
    )

    # Demo queries
    queries = [
        "How do I return a product?",
        "Tell me about the smart coffee grinder",
        "What shipping options do you have?",
        "Do you have a loyalty program? How does it work?",
    ]

    for query in queries:
        print(f"User: {query}")
        print("-" * 60)

        response = await agent.run(query)
        print(f"Agent: {response.text}")
        print("=" * 60)
        print()

    _qdrant_client.close()


if __name__ == "__main__":
    asyncio.run(main())
