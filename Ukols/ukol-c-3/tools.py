import sqlite3
from pathlib import Path

from agents.decorators import tool

DB_PATH = Path(__file__).with_name("products.db")

PRODUCTS = [
    ("Notebook Study 14", "notebook", 599.0, 7),
    ("Notebook Travel 13", "notebook", 899.0, 0),
    ("Notebook Pro 16", "notebook", 1299.0, 3),
    ("Monitor Office 24", "monitor", 149.0, 12),
    ("Monitor Design 27", "monitor", 329.0, 4),
    ("USB-C Hub", "accessory", 49.0, 0),
    ("Wireless Mouse", "accessory", 35.0, 18),
]


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL
        )
        """
    )
    connection.executemany(
        "INSERT OR IGNORE INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
        PRODUCTS,
    )
    connection.commit()
    return connection


@tool
def search_products(query: str) -> str:
    """Search the product database by product name or category."""
    with _connection() as con:
        rows = con.execute(
            """
            SELECT name, category, price, stock
            FROM products
            WHERE lower(name) LIKE lower(?) OR lower(category) LIKE lower(?)
            ORDER BY price
            """,
            (f"%{query}%", f"%{query}%"),
        ).fetchall()

    if not rows:
        return "No matching products found."

    return "\n".join(
        f"{r['name']} | category={r['category']} | price={r['price']:.2f} EUR | stock={r['stock']}"
        for r in rows
    )


@tool
def get_product(name: str) -> str:
    """Get exact product information from the database."""
    with _connection() as con:
        row = con.execute(
            "SELECT name, category, price, stock FROM products WHERE lower(name) = lower(?)",
            (name,),
        ).fetchone()

    if row is None:
        return "Product not found."

    return (
        f"{row['name']} | category={row['category']} | "
        f"price={row['price']:.2f} EUR | stock={row['stock']}"
    )


@tool
def list_products(only_in_stock: bool = False) -> str:
    """List products from the database, optionally only products currently in stock."""
    sql = "SELECT name, category, price, stock FROM products"
    if only_in_stock:
        sql += " WHERE stock > 0"
    sql += " ORDER BY category, price"

    with _connection() as con:
        rows = con.execute(sql).fetchall()

    return "\n".join(
        f"{r['name']} | category={r['category']} | price={r['price']:.2f} EUR | stock={r['stock']}"
        for r in rows
    )


@tool
def calculate(a: float, b: float, operation: str) -> str:
    """Calculate add, subtract, multiply, or divide for two numbers."""
    operations = {
        "add": a + b,
        "subtract": a - b,
        "multiply": a * b,
    }

    if operation == "divide":
        if b == 0:
            return "Error: division by zero."
        result = a / b
    elif operation in operations:
        result = operations[operation]
    else:
        return "Error: operation must be add, subtract, multiply, or divide."

    return str(result)
