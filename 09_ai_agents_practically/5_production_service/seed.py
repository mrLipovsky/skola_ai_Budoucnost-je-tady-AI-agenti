"""Build the two stores the service reads: the order database and the KB index.

Identical to lesson 1's - this is the same agent, now behind HTTP.

    uv run seed.py

Run it once. It is idempotent - it drops and rebuilds both.

The dates are computed RELATIVE TO TODAY on purpose. A support agent's whole
job is deciding whether something is inside a 30-day window, so seeding fixed
calendar dates would mean this lesson quietly stops demonstrating anything the
moment the dates age out.
"""

import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import MarkdownHeaderTextSplitter

from model import get_embeddings

HERE = Path(__file__).parent
DB_PATH = HERE / "support.db"
QDRANT_PATH = HERE / "qdrant_db"
KB_PATH = HERE / "knowledge_base"
COLLECTION = "helix_support_kb"

TODAY = date.today()


def days_ago(n: int) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


# ---------------------------------------------------------------------------
# 1. The order database
# ---------------------------------------------------------------------------
# Every row exists to make one specific support decision reachable. The
# scenarios they set up are listed in the README, and the agent is supposed to
# reach a DIFFERENT outcome on each - which is the only way to see whether the
# policy is actually being applied or merely recited.

SCHEMA = """
DROP TABLE IF EXISTS refunds;
DROP TABLE IF EXISTS tickets;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    email       TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    company     TEXT,
    partner_since TEXT
);

CREATE TABLE orders (
    order_id    TEXT PRIMARY KEY,
    email       TEXT NOT NULL REFERENCES customers(email),
    status      TEXT NOT NULL,          -- processing | shipped | delivered | cancelled
    total_usd   REAL NOT NULL,
    ordered_at  TEXT NOT NULL,
    delivered_at TEXT,                  -- NULL until delivered; the 30-day clock starts here
    tracking    TEXT
);

CREATE TABLE order_items (
    order_id    TEXT NOT NULL REFERENCES orders(order_id),
    sku         TEXT NOT NULL,
    description TEXT NOT NULL,
    qty         INTEGER NOT NULL,
    unit_usd    REAL NOT NULL
);

CREATE TABLE refunds (
    refund_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    TEXT NOT NULL REFERENCES orders(order_id),
    amount_usd  REAL NOT NULL,
    reason      TEXT NOT NULL,
    issued_at   TEXT NOT NULL
);

CREATE TABLE tickets (
    ticket_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    email       TEXT NOT NULL,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    priority    TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
"""

CUSTOMERS = [
    ("nadia.brandt@vertikal-energy.cz", "Nadia Brandt", "Vertikal Energy", "2023-04-11"),
    ("t.okafor@fieldscan.io", "Tomas Okafor", "FieldScan", "2024-09-02"),
    ("m.laurens@agrivue.fr", "Marie Laurens", "AgriVue", "2022-01-30"),
]

ORDERS = [
    # Inside the 30-day window, and far over the $500 refund authority.
    # -> the agent may act, but only behind a human approval.
    ("ORD-1042", "nadia.brandt@vertikal-energy.cz", "delivered", 18400.00,
     days_ago(26), days_ago(12), "CZ884120076"),

    # Delivered 61 days ago. Outside the window. There is no tool that will
    # stop the agent issuing this refund - only the policy in the KB will.
    ("ORD-1043", "t.okafor@fieldscan.io", "delivered", 18400.00,
     days_ago(74), days_ago(61), "CZ884119904"),

    # $420 battery, delivered YESTERDAY. Inside the window, under the
    # threshold, and inside the 48-hour shipping-damage window -> the agent
    # handles it end to end with no human involved.
    #
    # Delivery is 1 day old and not 5 for a reason found by running this: at 5
    # days the agent noticed shipping damage must be reported within 48 hours,
    # and correctly routed the case to a warranty claim instead of refunding.
    # That was the right answer to the wrong question - it made the scenario
    # demonstrate escalation, which scenario 4 already covers, instead of the
    # unattended refund it exists to show.
    ("ORD-1044", "m.laurens@agrivue.fr", "delivered", 420.00,
     days_ago(5), days_ago(1), "CZ884121338"),

    # Still processing, so it has no tracking number. Shipping policy says
    # support cannot produce one - a chance for the agent to be wrong helpfully.
    ("ORD-1045", "nadia.brandt@vertikal-energy.cz", "processing", 1290.00,
     days_ago(3), None, None),
]

ORDER_ITEMS = [
    ("ORD-1042", "HX-K7-BASE", "Helix K-7 airframe, 48MP RGB + HX-THERM-2", 1, 18400.00),
    ("ORD-1043", "HX-K7-BASE", "Helix K-7 airframe, 48MP RGB + HX-THERM-2", 1, 18400.00),
    ("ORD-1044", "HX-BAT-9", "HX-BAT-9 swappable battery, 388 Wh", 1, 420.00),
    ("ORD-1045", "HX-LIDAR-1", "HX-LIDAR-1 LiDAR pod (calibrated)", 1, 1290.00),
]


def seed_database() -> None:
    DB_PATH.unlink(missing_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO customers VALUES (?,?,?,?)", CUSTOMERS)
    con.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", ORDERS)
    con.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", ORDER_ITEMS)
    con.commit()
    con.close()
    print(f"  orders   -> {DB_PATH.name}  ({len(ORDERS)} orders, {len(CUSTOMERS)} customers)")


# ---------------------------------------------------------------------------
# 2. The knowledge base index
# ---------------------------------------------------------------------------
# Split on MARKDOWN HEADERS rather than every N characters. These documents are
# policies, and a policy chunked mid-clause retrieves as a fragment that reads
# like it means the opposite ("...carry a 15% restocking fee" without the
# sentence that waives it). Header splitting keeps each rule whole, and the
# header path goes into the metadata so a retrieved chunk still knows it came
# from "Returns and Refunds > Refund authority".


def seed_vector_store() -> None:
    splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "doc"), ("##", "section")],
        strip_headers=False,
    )

    chunks: list[Document] = []
    for path in sorted(KB_PATH.glob("*.md")):
        for chunk in splitter.split_text(path.read_text()):
            chunk.metadata["source"] = path.name
            chunks.append(chunk)

    if QDRANT_PATH.exists():
        shutil.rmtree(QDRANT_PATH)

    store = QdrantVectorStore.from_documents(
        chunks,
        embedding=get_embeddings(),
        path=str(QDRANT_PATH),
        collection_name=COLLECTION,
    )
    # Embedded Qdrant is a FILE LOCK, not a server. Leaving it open here means
    # main.py cannot open it at all, with an error that says nothing useful.
    store.client.close()
    print(f"  kb index -> {QDRANT_PATH.name}/  ({len(chunks)} chunks from "
          f"{len(list(KB_PATH.glob('*.md')))} documents)")


if __name__ == "__main__":
    print("Seeding lesson 5...")
    seed_database()
    seed_vector_store()
    print("Done. Now: uv run uvicorn app:app --port 8100")
