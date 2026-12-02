# Configuration

The NeMo Guardrails input rail is loaded by the application before each user request reaches the SQL-generation model. It uses NeMo's built-in regex input rail and requires no separate model or API key. The deterministic input scanner and sqlglot AST validator remain as defense-in-depth.
