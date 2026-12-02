"""Create a small SQLite orders dataset for local evaluation."""
from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import create_engine, text

def seed_database(url: str | None = None) -> None:
    url = url or os.getenv("DATABASE_URL", "sqlite:///./data/analytics.db")
    if url.startswith("sqlite:///"):
        db_file = url.removeprefix("sqlite:///").split("?", 1)[0]
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    engine = create_engine(url, **kwargs)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, order_date DATE NOT NULL, customer TEXT NOT NULL, product TEXT NOT NULL, quantity INTEGER NOT NULL, amount NUMERIC(10,2) NOT NULL)"))
        count = conn.execute(text("SELECT COUNT(*) FROM orders")).scalar_one()
        if count == 0:
            conn.execute(text("INSERT INTO orders (order_date, customer, product, quantity, amount) VALUES (:d,:c,:p,:q,:a)"), [
                {"d":"2025-01-12","c":"Asha","p":"Notebook","q":3,"a":450.00},
                {"d":"2025-01-23","c":"Ravi","p":"Pen set","q":5,"a":250.00},
                {"d":"2025-02-04","c":"Mina","p":"Desk lamp","q":1,"a":1200.00},
                {"d":"2025-02-18","c":"Asha","p":"Pen set","q":2,"a":100.00},
                {"d":"2025-03-02","c":"Ravi","p":"Notebook","q":4,"a":600.00},
                {"d":"2025-03-20","c":"Mina","p":"Desk lamp","q":2,"a":2400.00},
            ])
    engine.dispose()

if __name__ == "__main__":
    seed_database()
    print("Seeded data/analytics.db")
