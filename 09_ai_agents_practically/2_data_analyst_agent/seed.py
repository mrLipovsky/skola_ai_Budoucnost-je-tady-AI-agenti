"""Build the e-commerce database the analyst queries.

    uv run seed.py

18 months of orders for a fictional outdoor-equipment retailer. The data is
generated, not random: it has a seasonal shape, a category mix that differs by
month, and ONE PLANTED ANOMALY - a return spike that a real analyst would be
asked to explain.

The anomaly matters. A text-to-SQL demo over uniform random data can only ever
be asked questions whose answers are uninteresting, so it never shows whether
the agent can do the second half of the job: notice something and say what it
means. Here, question 2 in main.py has a real answer sitting in the data.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "analytics.db"

# Fixed seed: everyone running this lesson gets the same numbers, so the
# README can quote a result and still be right next month.
RNG = random.Random(20260810)

SCHEMA = """
DROP TABLE IF EXISTS returns;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id  INTEGER PRIMARY KEY,
    name         TEXT NOT NULL,
    country      TEXT NOT NULL,
    signup_date  TEXT NOT NULL
);

CREATE TABLE products (
    product_id   INTEGER PRIMARY KEY,
    name         TEXT NOT NULL,
    category     TEXT NOT NULL,
    unit_price   REAL NOT NULL
);

CREATE TABLE orders (
    order_id     INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date   TEXT NOT NULL,
    status       TEXT NOT NULL          -- completed | cancelled
);

CREATE TABLE order_items (
    order_id     INTEGER NOT NULL REFERENCES orders(order_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    quantity     INTEGER NOT NULL,
    unit_price   REAL NOT NULL          -- price AT TIME OF SALE, may differ from products
);

CREATE TABLE returns (
    return_id    INTEGER PRIMARY KEY,
    order_id     INTEGER NOT NULL REFERENCES orders(order_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    quantity     INTEGER NOT NULL,
    reason       TEXT NOT NULL,
    returned_at  TEXT NOT NULL
);

CREATE INDEX idx_orders_date ON orders(order_date);
CREATE INDEX idx_items_order ON order_items(order_id);
"""

PRODUCTS = [
    # (name, category, price)
    ("Ridgeline 2P Tent", "Tents", 389.00),
    ("Basecamp 4P Tent", "Tents", 549.00),
    ("Summit Bivy", "Tents", 219.00),
    ("Alpine 800 Down Bag", "Sleeping", 429.00),
    ("Trailrest Sleeping Pad", "Sleeping", 129.00),
    ("Hollowfibre Bag -5C", "Sleeping", 189.00),
    ("Kestrel 45L Pack", "Packs", 259.00),
    ("Kestrel 65L Pack", "Packs", 309.00),
    ("Daybreak 22L Pack", "Packs", 119.00),
    ("Stormshell Jacket", "Apparel", 349.00),
    ("Microgrid Fleece", "Apparel", 139.00),
    ("Traverse Trousers", "Apparel", 159.00),
    ("Pathfinder GPS Watch", "Electronics", 479.00),
    ("Lumen 400 Headtorch", "Electronics", 89.00),
    ("PowerCell 20k Battery", "Electronics", 109.00),
    ("Titan Trekking Poles", "Accessories", 149.00),
    ("Vortex Water Filter", "Accessories", 99.00),
    ("Cookset Duo", "Accessories", 79.00),
]

COUNTRIES = ["CZ", "DE", "AT", "PL", "SK", "NL", "FR"]
FIRST = ["Nadia", "Tomas", "Marie", "Jonas", "Petra", "Lukas", "Eva", "Filip",
         "Klara", "Adam", "Sofia", "Milan", "Iva", "Radek", "Hana", "Ondrej"]
LAST = ["Brandt", "Okafor", "Laurens", "Vesely", "Holub", "Novak", "Kral",
        "Simek", "Bauer", "Weiss", "Marek", "Dvorak", "Fischer", "Kovac"]

RETURN_REASONS = ["too small", "changed mind", "arrived damaged",
                  "not as described", "faulty zip", "faulty seam"]

# >> THE PLANTED ANOMALY.
# >> In this month, Apparel returns jump from a background rate of ~3.5% to
# >> 60%, and the reason is overwhelmingly one specific defect rather than the
# >> usual spread. That is what a returns investigation actually looks like:
# >> the RATE moves and the REASON MIX moves with it. An agent that only
# >> reports "returns were high in month X" has done half the job.
# >>
# >> The 60% is high because the FIRST version of this file used 28% and the
# >> anomaly did not survive contact with the seasonality: November is a
# >> low-volume month, Apparel is 3 of 18 products, and the resulting ~8%
# >> month rate was indistinguishable from the noise in other small months
# >> (Feb 2026 hit 7.8% by chance alone). A planted signal has to beat the
# >> noise floor of its own dataset, and the only way to find out is to query
# >> it afterwards - which is why this comment exists.
ANOMALY_MONTH = "2025-11"
ANOMALY_CATEGORY = "Apparel"
ANOMALY_REASON = "faulty seam"
ANOMALY_RETURN_RATE = 0.60
BACKGROUND_RETURN_RATE = 0.035

START = date(2025, 3, 1)
END = date(2026, 8, 1)

# Roughly seasonal: camping gear sells in summer. November is lifted for Black
# Friday, which is both realistic and what gives the anomaly month enough
# volume for its return rate to be a signal rather than a small-sample wobble.
MONTH_WEIGHT = {1: 0.5, 2: 0.6, 3: 0.9, 4: 1.2, 5: 1.5, 6: 1.8,
                7: 1.9, 8: 1.7, 9: 1.2, 10: 0.9, 11: 1.4, 12: 1.1}


def build() -> None:
    DB_PATH.unlink(missing_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)

    # customers
    customers = []
    for cid in range(1, 221):
        name = f"{RNG.choice(FIRST)} {RNG.choice(LAST)}"
        signup = START - timedelta(days=RNG.randint(0, 400))
        customers.append((cid, name, RNG.choice(COUNTRIES), signup.isoformat()))
    con.executemany("INSERT INTO customers VALUES (?,?,?,?)", customers)

    # products
    products = [(i + 1, n, c, p) for i, (n, c, p) in enumerate(PRODUCTS)]
    con.executemany("INSERT INTO products VALUES (?,?,?,?)", products)
    by_category: dict[str, list] = {}
    for p in products:
        by_category.setdefault(p[2], []).append(p)

    orders, items, returns = [], [], []
    order_id, return_id = 0, 0

    day = START
    while day < END:
        month_key = day.strftime("%Y-%m")
        # orders per day, seasonally weighted
        n_orders = RNG.randint(2, 6)
        n_orders = max(1, round(n_orders * MONTH_WEIGHT[day.month]))

        for _ in range(n_orders):
            order_id += 1
            customer_id = RNG.randint(1, 220)
            status = "cancelled" if RNG.random() < 0.04 else "completed"
            orders.append((order_id, customer_id, day.isoformat(), status))

            # RNG.sample, not repeated RNG.choice: an order must not contain
            # the same product twice. It reads like a harmless detail and is
            # not - returns join back on (order_id, product_id), so a
            # duplicated pair silently multiplies rows on that join and every
            # return-rate number in the lesson comes out wrong.
            for product in RNG.sample(products, RNG.randint(1, 3)):
                qty = RNG.randint(1, 2)
                # Sale price drifts a little from list - discounts, promos.
                sale_price = round(product[3] * RNG.uniform(0.85, 1.0), 2)
                items.append((order_id, product[0], qty, sale_price))

                if status != "completed":
                    continue

                # Return probability: background, unless this is the anomaly.
                in_anomaly = (month_key == ANOMALY_MONTH
                              and product[2] == ANOMALY_CATEGORY)
                p_return = ANOMALY_RETURN_RATE if in_anomaly else BACKGROUND_RETURN_RATE
                if RNG.random() < p_return:
                    return_id += 1
                    reason = (ANOMALY_REASON if in_anomaly and RNG.random() < 0.8
                              else RNG.choice(RETURN_REASONS))
                    returned = day + timedelta(days=RNG.randint(3, 21))
                    returns.append((return_id, order_id, product[0], qty,
                                    reason, returned.isoformat()))
        day += timedelta(days=1)

    con.executemany("INSERT INTO orders VALUES (?,?,?,?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?,?,?,?)", items)
    con.executemany("INSERT INTO returns VALUES (?,?,?,?,?,?)", returns)
    con.commit()

    print(f"  {len(customers):>6} customers")
    print(f"  {len(products):>6} products")
    print(f"  {len(orders):>6} orders   ({START} to {END})")
    print(f"  {len(items):>6} order items")
    print(f"  {len(returns):>6} returns")
    con.close()


if __name__ == "__main__":
    print(f"Seeding {DB_PATH.name}...")
    build()
    print("Done. Now: uv run main.py")
