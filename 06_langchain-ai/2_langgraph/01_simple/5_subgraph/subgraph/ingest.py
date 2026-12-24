"""Embed subgraph/documents/ into a local (embedded) Qdrant vector store.

Run this ONCE to build subgraph/qdrant_db (it is committed to the repo, so students
can run the parent main.py directly without re-embedding). Re-run only when the
documents change.

Requires LM Studio running on http://localhost:1234 with the embedding model
`text-embedding-nomic-embed-text-v1.5` available (it JIT-loads on first call).
"""

import shutil
from pathlib import Path

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Resolve paths relative to THIS file, so it works from any working directory.
HERE = Path(__file__).parent
DOCS_DIR = HERE / "documents"
QDRANT_PATH = str(HERE / "qdrant_db")
COLLECTION = "helix_kb"

# Embeddings served locally by LM Studio (OpenAI-compatible API).
# check_embedding_ctx_length=False -> send raw strings instead of tiktoken token ids.
embeddings = OpenAIEmbeddings(
    model="text-embedding-nomic-embed-text-v1.5",
    base_url="http://localhost:1234/v1",
    api_key="lmstudio",
    check_embedding_ctx_length=False,
)


def load_documents() -> list[Document]:
    """Load every .md file in documents/ as a LangChain Document."""
    docs: list[Document] = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        docs.append(Document(page_content=text, metadata={"source": path.name}))
    return docs


def main():
    docs = load_documents()
    print(f"Loaded {len(docs)} documents from {DOCS_DIR}")

    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120)
    chunks = splitter.split_documents(docs)
    print(f"Split into {len(chunks)} chunks")

    # Rebuild from scratch so re-running is idempotent.
    if Path(QDRANT_PATH).exists():
        shutil.rmtree(QDRANT_PATH)

    QdrantVectorStore.from_documents(
        documents=chunks,
        embedding=embeddings,
        path=QDRANT_PATH,  # local/embedded Qdrant -> committable folder, no server
        collection_name=COLLECTION,
    )
    print(f"Embedded {len(chunks)} chunks into {QDRANT_PATH} (collection '{COLLECTION}')")


if __name__ == "__main__":
    main()
