from sqlalchemy import create_engine, text
from app.database import Database
from app.agent import AnalyticsAgent

def test_column_error_is_reflected_and_retried():
    db = Database("sqlite://")
    with db.engine.begin() as conn:
        conn.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, order_date TEXT)"))
        conn.execute(text("INSERT INTO orders VALUES (1, '2025-01-01')"))
    agent = AnalyticsAgent(db, api_key="", max_retries=3)
    calls = {"n": 0}
    class FakeResponse:
        def __init__(self, content): self.content = content
    class FakeLLM:
        def invoke(self, _prompt):
            calls["n"] += 1
            return FakeResponse("SELECT created_at FROM orders" if calls["n"] == 1 else "SELECT order_date FROM orders")
    agent.llm = FakeLLM()
    result = agent.ask("Show orders sorted by date")
    assert result["db_result"] == [{"order_date": "2025-01-01"}]
    assert result["retry_count"] == 1

def test_retry_limit_stops_after_three_attempts():
    db = Database("sqlite://")
    with db.engine.begin() as conn:
        conn.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, order_date TEXT)"))
    agent = AnalyticsAgent(db, api_key="", max_retries=3)
    calls = {"n": 0}
    class FakeResponse:
        content = "SELECT missing_column FROM orders"
    class FakeLLM:
        def invoke(self, _prompt):
            calls["n"] += 1
            return FakeResponse()
    agent.llm = FakeLLM()
    result = agent.ask("Show missing data")
    assert result["retry_count"] == 3
    assert calls["n"] == 4
    assert "failed after 3 correction attempt(s)" in result["error_message"]

def test_local_openai_compatible_endpoint_needs_no_api_key():
    agent = AnalyticsAgent(Database("sqlite://"), model="llama3.2", base_url="http://localhost:11434/v1")
    assert agent.llm is not None

def test_nemo_guardrail_blocks_before_database_execution():
    db = Database("sqlite://")
    with db.engine.begin() as conn:
        conn.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, order_date TEXT)"))
        conn.execute(text("INSERT INTO orders VALUES (1, '2025-01-01')"))
    agent = AnalyticsAgent(db)

    result = agent.ask("DROP TABLE orders; --")

    assert result["blocked"] is True
    assert db.query("SELECT id FROM orders") == [{"id": 1}]
