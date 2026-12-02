# Configuration

Runtime secrets and database selection live in the root `.env` file (copy `.env.example`). This directory contains a starter NeMo Guardrails configuration.

The app always uses its deterministic local input scanner and SQL AST validator. NeMo Guardrails is an optional deployment layer: install `nemoguardrails`, set `NEMO_CONFIG_PATH=./configs/nemo`, and connect the runtime's request hook to `check_user_input` before enabling model calls.
