"""SQLAlchemy database access and schema reflection."""
from __future__ import annotations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

class Database:
    def __init__(self, url: str):
        kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(url, future=True, **kwargs)

    def schema_text(self) -> str:
        inspector = inspect(self.engine)
        lines = []
        for table in inspector.get_table_names():
            cols = [f"{c['name']} ({c['type']})" for c in inspector.get_columns(table)]
            lines.append(f"{table}: " + ", ".join(cols))
        return "\n".join(lines) if lines else "No tables found."

    def query(self, sql: str) -> list[dict]:
        with self.engine.connect() as conn:
            result = conn.execute(text(sql))
            return [dict(row) for row in result.mappings().all()]
