"""LangGraph SQL generation, execution, and bounded reflection loop."""
from __future__ import annotations
import os, re
from typing import TypedDict, Any
from langgraph.graph import StateGraph, END
from app.database import Database
from app.security import check_user_input, validate_read_only, SecurityError

class AgentState(TypedDict, total=False):
    user_query: str
    schema: str
    generated_sql: str
    db_result: list[dict[str, Any]]
    error_message: str
    retry_count: int
    blocked: bool
    logs: list[str]

class AnalyticsAgent:
    def __init__(
        self,
        database: Database,
        model: str = "gpt-4o-mini",
        api_key: str = "",
        base_url: str = "",
        max_retries: int | None = None,
    ):
        self.database = database
        self.model = model
        self.api_key = api_key
        self.max_retries = min(3, max(0, int(max_retries if max_retries is not None else os.getenv("MAX_RETRIES", "3"))))
        self.llm = None
        if api_key or base_url:
            from langchain_openai import ChatOpenAI
            self.llm = ChatOpenAI(
                model=model,
                api_key=api_key or "ollama",
                base_url=base_url or None,
                temperature=0,
            )
        graph = StateGraph(AgentState)
        graph.add_node("inspect_schema", self.inspect_schema_node)
        graph.add_node("generate_sql", self.generate_sql_node)
        graph.add_node("execute_query", self.execute_query_node)
        graph.add_node("reflect", self.reflection_node)
        graph.set_entry_point("inspect_schema")
        graph.add_edge("inspect_schema", "generate_sql")
        graph.add_edge("generate_sql", "execute_query")
        graph.add_conditional_edges("execute_query", self.route_after_execution, {"reflect": "reflect", "done": END})
        graph.add_edge("reflect", "generate_sql")
        self.graph = graph.compile()

    def inspect_schema_node(self, state: AgentState) -> AgentState:
        return {"schema": self.database.schema_text(), "logs": state.get("logs", []) + ["Reflected database schema."]}

    def generate_sql_node(self, state: AgentState) -> AgentState:
        if self.llm is None:
            raise RuntimeError("Set OPENAI_API_KEY or configure LLM_BASE_URL in .env to generate SQL.")
        correction = ""
        if state.get("error_message"):
            correction = f"\nThe previous SQL failed with this database error: {state['error_message']}\nFix the SQL using the schema."
        dialect = self.database.engine.dialect.name
        dialect_guidance = ""
        if dialect == "sqlite":
            dialect_guidance = (
                "\nFor date grouping in SQLite, use strftime('%Y-%m', date_column) "
                "for year-month grouping; do not use EXTRACT(...)."
            )
        prompt = f"""You generate one read-only SQL SELECT query for the connected database. Return SQL only, without markdown.
SQL dialect: {dialect}{dialect_guidance}
Schema:\n{state.get('schema','')}\nQuestion: {state['user_query']}{correction}
Never modify data or schema. Use only tables and columns in the schema."""
        response = self.llm.invoke(prompt)
        sql = response.content if isinstance(response.content, str) else str(response.content)
        sql = re.sub(r"^```(?:sql)?\s*|\s*```$", "", sql.strip(), flags=re.I)
        return {"generated_sql": sql, "error_message": "", "logs": state.get("logs", []) + [f"Generated SQL (attempt {state.get('retry_count', 0) + 1})."]}

    def execute_query_node(self, state: AgentState) -> AgentState:
        try:
            safe_sql = validate_read_only(state["generated_sql"])
            rows = self.database.query(safe_sql)
            return {"db_result": rows, "error_message": "", "logs": state.get("logs", []) + [f"Query returned {len(rows)} row(s)."]}
        except SecurityError as exc:
            return {"db_result": [], "error_message": str(exc), "blocked": True, "logs": state.get("logs", []) + [f"Blocked unsafe SQL: {exc}"]}
        except Exception as exc:
            return {"db_result": [], "error_message": str(exc), "logs": state.get("logs", []) + [f"Database execution error: {exc}"]}

    def reflection_node(self, state: AgentState) -> AgentState:
        count = state.get("retry_count", 0) + 1
        return {"retry_count": count, "logs": state.get("logs", []) + [f"Reflection retry {count}/{self.max_retries}: correcting SQL from database feedback."]}

    def route_after_execution(self, state: AgentState) -> str:
        if state.get("blocked") or not state.get("error_message"):
            return "done"
        return "reflect" if state.get("retry_count", 0) < self.max_retries else "done"

    def ask(self, question: str) -> AgentState:
        try:
            check_user_input(question)
        except SecurityError as exc:
            return {"user_query": question, "blocked": True, "error_message": str(exc), "retry_count": 0, "logs": ["Input blocked before reaching the language model."]}
        state = self.graph.invoke({"user_query": question, "retry_count": 0, "logs": []})
        if state.get("error_message") and not state.get("blocked"):
            state["error_message"] = f"Query failed after {state.get('retry_count', 0)} correction attempt(s): {state['error_message']}"
        return state
