# Contributing to BOB Mailer

Thank you for contributing to **BOB Mailer** (*Break Ordinary Boundaries*). Every contribution is held to the same engineering discipline: **clear boundaries, honest evidence, zero credential leaks, and reproducible local verification.**

## Development Setup

BOB Mailer targets **Python 3.14** (`>=3.14,<3.15`) managed with [`uv`](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/div197/BOB-Mailer.git
cd BOB-Mailer
uv sync --extra dev
```

For zero-credential end-to-end SMTP testing locally (no external API keys required):

```bash
docker compose -f docker-compose.dev.yml up -d --build
# BOB Mailer Dev API: http://127.0.0.1:8091
# Mailpit Web UI:     http://127.0.0.1:8025
```

## Required Local Verification Gates

GitHub Actions are intentionally not used in this repository (**do not add `.github/workflows/`**). All contributors must run the full local gate suite before opening a PR:

```bash
uv lock --check
uv run --frozen --extra dev pytest -v
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv run --frozen --extra dev pip-audit -r requirements.txt
docker compose config --quiet
docker compose -f docker-compose.dev.yml config --quiet
```

## Engineering & Review Standards

1. **Preserve the Truth Boundary**: Separate *verified locally* from *live verified*. Never claim real mailbox delivery without controlled provider evidence.
2. **Add Regression Tests**: Every security fix, schema migration, API route, or provider contract change must include a focused test in `tests/test_v3_contracts.py`.
3. **Zero New Heavy Infrastructure**: Do not introduce Celery, Redis, Postgres, Temporal, or frontend build frameworks without an approved Architecture Decision Record in `docs/ARCHITECTURE-DECISIONS.md`.
4. **Preserve Compatibility**: Keep existing SQLite migration paths (`PRAGMA user_version`) backward-compatible and preserve legacy `ZEPOMAIL_*` env aliases.
5. **Zero Secret Leaks**: Never commit `.env`, `*.db*`, real API keys, webhook secrets, or personal recipient emails. Inspect `git diff` before pushing.
6. **Clean Atomic Commits**: Use conventional commit prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).

## Pull Request Checklist

- [ ] All local verification gates pass cleanly (`pytest`, `ruff`, `compileall`, `uv lock --check`, `pip-audit`).
- [ ] New behavior is covered by regression tests and updated docs (`docs/API-REFERENCE.md`, `docs/CLI-REFERENCE.md`, or `docs/CAPABILITIES.md`).
- [ ] `git diff` contains zero secrets, local filesystem paths, or real personal email addresses.
- [ ] No `.github/workflows/` files were added.
