# SQL & Database Analytics Agent

A local-first natural-language database analytics project built with LangGraph, SQLAlchemy, Streamlit, and Plotly. It reflects the live schema, generates a read-only query, validates SQL with sqlglot before execution, and feeds database errors back to the model for up to three correction attempts.

## Requirements

Python 3.11 or newer. SQLite is the default and requires no database server. PostgreSQL is supported by setting an appropriate SQLAlchemy `DATABASE_URL` and installing its driver (for example, `psycopg[binary]`).

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python seed.py
streamlit run app.py
```

For LLM-powered queries, either add an `OPENAI_API_KEY` and set `OPENAI_MODEL=gpt-4o-mini`, or use a local Ollama model without an API key:

```powershell
ollama pull llama3.2
```

Set `OPENAI_MODEL=llama3.2` and `LLM_BASE_URL=http://localhost:11434/v1` in `.env`, then restart Streamlit. The sample database is `data/analytics.db`; the sidebar can also seed it. Keep secrets in `.env`, which is ignored by Git.

## Safety and correction flow

User input is screened before it reaches the model. Model output is parsed as a single SQL statement and only SELECT or read-only set-operation ASTs are accepted; DDL, DML, SELECT INTO, multiple statements, and malformed SQL are blocked. Database execution errors trigger a reflection prompt with the schema and database error, for at most three retries.

Raw user input passes through a NeMo Guardrails regex input rail before it reaches the SQL-generation model. A deterministic local scanner provides a second input check, and sqlglot independently validates every generated SQL statement before execution. The NeMo input rail is rule-based and does not require another model or an API key.

## Tests

```powershell
pytest
```

Tests cover the read-only boundary, injection screening, and recovery from a nonexistent column such as `created_at` to the real `order_date` column.
