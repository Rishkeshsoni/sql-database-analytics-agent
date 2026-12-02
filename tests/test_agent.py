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

def test_sqlite_dialect_guides_month_grouping():
    db = Database("sqlite://")
    with db.engine.begin() as conn:
        conn.execute(text("CREATE TABLE orders (order_date TEXT, amount REAL)"))
        conn.execute(text("INSERT INTO orders VALUES ('2025-01-12', 450), ('2025-01-23', 250), ('2025-02-04', 1200), ('2025-02-18', 100), ('2025-03-02', 600), ('2025-03-20', 2400)"))
    agent = AnalyticsAgent(db, api_key="")
    prompts = []

    class FakeResponse:
        def __init__(self, content): self.content = content

    class FakeLLM:
        def invoke(self, prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                return FakeResponse("SELECT SUM(amount), EXTRACT(MONTH FROM order_date) FROM orders GROUP BY EXTRACT(MONTH FROM order_date)")
            return FakeResponse("SELECT strftime('%Y-%m', order_date) AS month, SUM(amount) AS total_sales FROM orders GROUP BY month ORDER BY month")

    agent.llm = FakeLLM()
    result = agent.ask("Show total sales by month")

    assert result["db_result"] == [
        {"month": "2025-01", "total_sales": 700.0},
        {"month": "2025-02", "total_sales": 1300.0},
        {"month": "2025-03", "total_sales": 3000.0},
    ]
    assert result["retry_count"] == 1
    assert "SQL dialect: sqlite" in prompts[0]
    assert "strftime('%Y-%m', date_column)" in prompts[0]
    assert "EXTRACT(...)" in prompts[0]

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
