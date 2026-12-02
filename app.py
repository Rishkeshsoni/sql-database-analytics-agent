"""Streamlit interface for the SQL & Database Analytics Agent."""
from __future__ import annotations
import os
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine
from app.agent import AnalyticsAgent
from app.database import Database

load_dotenv()
st.set_page_config(page_title="SQL Analytics Agent", page_icon=":bar_chart:", layout="wide")
st.title("SQL & Database Analytics Agent")
st.caption("Ask questions about your data. The agent inspects the schema, generates read-only SQL, and self-corrects database errors.")

@st.cache_resource
def get_agent(url: str, model: str, key: str, base_url: str) -> AnalyticsAgent:
    db = Database(url)
    return AnalyticsAgent(db, model=model, api_key=key, base_url=base_url)

url = os.getenv("DATABASE_URL", "sqlite:///./data/analytics.db")
model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
key = os.getenv("OPENAI_API_KEY", "")
base_url = os.getenv("LLM_BASE_URL", "")
Path("data").mkdir(exist_ok=True)
agent = get_agent(url, model, key, base_url)
with st.sidebar:
    st.header("Database")
    st.code(url, language=None)
    if st.button("Seed sample data", use_container_width=True):
        from seed import seed_database
        seed_database(url)
        st.success("Sample orders data is ready.")
    st.caption("For a different database, set DATABASE_URL in .env and restart Streamlit.")
    if not key and not base_url:
        st.info("Set OPENAI_API_KEY or LLM_BASE_URL in .env to enable natural-language SQL generation.")
    elif base_url:
        st.caption(f"LLM endpoint: {base_url} (local or OpenAI-compatible)")

question = st.text_area("Ask a question", placeholder="Show total sales by month", height=100)
if st.button("Run query", type="primary", disabled=not question.strip()):
    with st.spinner("Inspecting schema and querying safely..."):
        try:
            result = agent.ask(question)
        except Exception as exc:
            st.error(str(exc))
        else:
            if result.get("blocked"):
                st.warning(result.get("error_message", "Request blocked by security guardrails."))
            elif result.get("error_message"):
                st.error(result["error_message"])
            else:
                st.success("Query completed")
                rows = result.get("db_result", [])
                if rows:
                    frame = pd.DataFrame(rows)
                    st.dataframe(frame, use_container_width=True, hide_index=True)
                    numeric = frame.select_dtypes(include="number").columns.tolist()
                    if len(frame.columns) >= 2 and numeric:
                        category = next((c for c in frame.columns if c not in numeric), None)
                        if category:
                            xcol = st.selectbox("Chart category", [category] + [c for c in frame.columns if c != category], key="chart_x")
                            ycol = st.selectbox("Chart values", numeric, key="chart_y")
                            kind = st.selectbox("Chart type", ["Bar", "Line", "Pie"])
                            if kind == "Pie":
                                fig = px.pie(frame, names=xcol, values=ycol)
                            elif kind == "Line":
                                fig = px.line(frame, x=xcol, y=ycol, markers=True)
                            else:
                                fig = px.bar(frame, x=xcol, y=ycol)
                            st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("The query returned no rows.")
            with st.expander("Generated SQL"):
                st.code(result.get("generated_sql") or "No SQL generated", language="sql")
            with st.expander("Execution and self-correction log"):
                st.write(f"Retries: {result.get('retry_count', 0)} / {agent.max_retries}")
                for entry in result.get("logs", []):
                    st.write(entry)
