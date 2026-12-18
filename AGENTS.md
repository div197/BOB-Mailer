# AGENTS.md — Universal Agent Instructions for BOB Mailer

This repository maintains its authoritative agent operating guide in [`CLAUDE.md`](CLAUDE.md). All coding agents (**Codex, Claude Code, Antigravity, Cursor, Gemini CLI, Copilot**) must follow [`CLAUDE.md`](CLAUDE.md) and these core invariants:

## Hard Boundaries

1. **Truth Boundary**: Distinguish *verified locally* from *live verified*. Never claim real mailbox delivery without controlled provider evidence.
2. **Zero Credential Leaks**: Never commit, print, or log `.env`, `ZEPTOMAIL_API_KEY`, `API_AUTH_TOKEN`, `WEBHOOK_SECRET`, `SMTP_PASSWORD`, or personal recipient email addresses.
3. **No GitHub Actions**: Do not create `.github/workflows/` unless the maintainer explicitly reverses this policy.
4. **Immutable Template Provenance**: Queued jobs lock `template_artifact_id`, `template_artifact_revision`, and `template_artifact_sha256` at enqueue time (enforced by Python and SQLite `BEFORE UPDATE` triggers).
5. **Single-Container Simplicity**: Keep the zero-broker SQLite WAL + stdlib HTTP/SMTP/MCP architecture; do not introduce Celery, Redis, or Postgres without an ADR.

## Required Local Verification Gates

```bash
uv lock --check
uv run --frozen --extra dev pytest -v
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv run --frozen --extra dev pip-audit -r requirements.txt
docker compose config --quiet
docker compose -f docker-compose.dev.yml config --quiet
```

## Native MCP Tooling

AI agents can inspect queue health, enqueue emails, replay DLQ jobs, list immutable artifacts, and inspect the webhook outbox directly over stdio:

```bash
bob-mailer mcp
```

See [`CLAUDE.md`](CLAUDE.md), [`docs/API-REFERENCE.md`](docs/API-REFERENCE.md), and [`docs/CAPABILITIES.md`](docs/CAPABILITIES.md) for the complete architecture and contract ledger.
