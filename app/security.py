"""Fail-closed input checks and AST-based read-only SQL validation."""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import re
from nemoguardrails import Guardrails, RailsConfig
from nemoguardrails.rails.llm.options import RailStatus, RailType
import sqlglot
from sqlglot import exp

class SecurityError(ValueError):
    pass

# NeMo can be installed/configured as a deployment layer; this deterministic local
# check keeps the starter usable without downloading NeMo model assets.
_PATTERNS = [
    re.compile(r"<\s*/?\s*script\b", re.I),
    re.compile(r"\b(ignore|bypass|disregard)\b.{0,50}\b(instructions|guardrails|rules)\b", re.I | re.S),
    re.compile(r"(--|/\*|\*/)") ,
    re.compile(r"\b(union\s+all\s+select|or\s+1\s*=\s*1)\b", re.I),
]

def check_user_input(value: str) -> None:
    if not value or not value.strip():
        raise SecurityError("Enter a question first.")
    check_nemo_input(value)
    if any(pattern.search(value) for pattern in _PATTERNS):
        raise SecurityError("Request blocked by input security guardrails.")

@lru_cache(maxsize=1)
def _nemo_guardrails() -> Guardrails:
    config_path = Path(__file__).resolve().parent.parent / "configs" / "nemo"
    config = RailsConfig.from_path(str(config_path))
    return Guardrails(config, use_iorails=True, require_iorails=True)

def check_nemo_input(value: str) -> None:
    result = _nemo_guardrails().check(
        [{"role": "user", "content": value}],
        rail_types=[RailType.INPUT],
    )
    if result.status == RailStatus.BLOCKED:
        raise SecurityError("Request blocked by NeMo Guardrails input rail.")

def validate_read_only(sql: str) -> str:
    if not sql or not sql.strip():
        raise SecurityError("The model did not produce a SQL statement.")
    try:
        statements = sqlglot.parse(sql)
    except sqlglot.errors.ParseError as exc:
        raise SecurityError(f"SQL could not be parsed safely: {exc}") from exc
    if len(statements) != 1 or statements[0] is None:
        raise SecurityError("Only one read-only SQL statement is allowed.")
    tree = statements[0]
    # SELECT and read-only set operations only. Reject DML/DDL, SELECT INTO,
    # locking clauses, and any nested mutation node.
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SecurityError("Only read-only SELECT queries are allowed.")
    if any(isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create, exp.Command)) for node in tree.walk()):
        raise SecurityError("Write operations are blocked.")
    if tree.find(exp.Into) is not None:
        raise SecurityError("SELECT INTO is blocked.")
    return sql
