"""A local embedding model for semantic search in the store.

Same library as the Qdrant lessons in 03_DB. It runs inside this Python
process - no server, no API key. The first run downloads the model (87 MB).

The store accepts a plain function list[str] -> list[vector], so no LangChain
embeddings class is needed.
"""

import logging
import os
import threading

# quiet the startup noise: a torch warning on macOS and a progress bar
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
logging.getLogger("torch.distributed.elastic.multiprocessing.redirects").setLevel(logging.ERROR)

from sentence_transformers import SentenceTransformer  # noqa: E402

MODEL = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
DIMS = 384  # this model gives vectors with 384 numbers

# The agent runs parallel tool calls in parallel threads. Two remember() calls
# in one turn = two encode() calls at the same time, and that crashes the
# process (segfault). The lock lets only one thread embed at a time.
_lock = threading.Lock()


def embed(texts: list[str]) -> list[list[float]]:
    with _lock:
        return MODEL.encode(texts).tolist()


# what the store needs: how to embed, how long a vector is, which field to embed
INDEX = {"embed": embed, "dims": DIMS, "fields": ["fact"]}
