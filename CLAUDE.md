# BOB Mailer v3 — Agent Operating Guide

BOB means **Break Ordinary Boundaries**. This file is the authoritative
repository-local operating guide for agents working on the v3 line.

## Truth boundary

The live source tree, tests, configuration schema, and provider documentation
are authoritative. Keep these claims strictly separate:

- **Proven locally**: code-path behavior verified by `pytest`, Ruff, compile
  checks, `uv lock --check`, `pip-audit`, and isolated transport/container tests.
- **Live verified (2026-12-18)**: OrbStack Docker Compose deployment
  (`bob-mailer serve`, non-root `uid=10001`, persistent `/data` SQLite WAL +
  audit DB surviving `docker compose restart` and zero-loss migration to
  `PRAGMA user_version = 4`), live ZeptoMail India HTTP `201` submission with
  real `request_id`, confirmed Gmail Primary Inbox receipt, and isolated
  offline Mailpit SMTP E2E verification (`docker-compose.dev.yml`).
- **Operationally pending**: public HTTPS webhook exposure/ZeptoMail dashboard
  registration + live signed webhook round trip, scheduled off-host backups,
  and rotating any token previously pasted in chat.
- **Never claim**: a real email was delivered unless a controlled live test
  produced provider evidence.

Never paste credentials into source control, chat, test output, logs, memory,
or commit messages. Keep `.env` untracked (`0600`).

## Runtime and verification gates

The release target is Python `>=3.14,<3.15` pinned in `uv.lock`:

```bash
uv sync --extra dev
uv lock --check
uv run --frozen --extra dev pytest -q
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv run --frozen --extra dev pip-audit -r requirements.txt
docker compose config --quiet
```

GitHub Actions are intentionally not used in this repository. Do not create
`.github/workflows` unless the user explicitly reverses this decision.

## Architecture

```text
CLI / Authenticated HTTP API / Signed Webhook Ingress
            ↓
HTMLParser sanitization + Idempotency-Key dedup + X-Request-ID
            ↓
SQLite WAL (jobs, leases, idempotency_keys, email_events, webhook_outbox, rate_limits)
+ colocated SQLite audit_log
            ↓
BOBSupervisor (API + Worker + Scheduler)
            ↓
EmailProvider registry → ZeptoMailer (zeptomail) | SMTPMailer (smtp / Mailpit)
            ↓
Provider result + durable signed webhook outbox + analytics + Prometheus metrics
```

The queue is at-least-once locally; caller `Idempotency-Key` deduplicates
enqueue retries (`409` on payload mismatch). Keep `client_reference` stable and
treat provider acceptance (`submitted`) separately from delivery webhooks.

## Important modules

| Module | Boundary |
|---|---|
| `src/config.py` | Pydantic settings, `repr=False` on all secrets, ZeptoMail/SMTP/API/webhook/worker config |
| `src/providers.py` | `EmailProvider` protocol, lazy registry (`zeptomail`, `smtp`) |
| `src/sender.py` | ZeptoMail HTTP adapter, `Zoho-enczapikey` prefix normalization, `reply_to` contract |
| `src/providers_smtp.py` | Zero-dependency stdlib SMTP adapter (Mailpit dev + standard SMTP relays) |
| `src/database.py` | SQLite WAL schema, versioned migrations (`PRAGMA user_version = 4`), leases, `template_artifacts`, `idempotency_keys`, `webhook_outbox`, `email_events`, hot `backup()` |
| `src/queue.py` | Validated/idempotent enqueue, atomic dequeue, timeline events, DLQ list/replay |
| `src/worker.py` | `to`/`cc`/`bcc` suppression filter, queue-owned retries (`retry=False`), 4xx fast-fail, metrics & audit |
| `src/scheduler.py` | Campaign triggers, stale-lease recovery (`lease_cutoff=utc_now()`), bounce suppression, webhook outbox retry |
| `src/supervisor.py` | Unified `BOBSupervisor` (`bob-mailer serve`) with `SIGTERM` handling & fail-fast secret guardrails |
| `src/webhooks.py` | ZeptoMail `producer-signature` HMAC + TTL, atomic receipt + durable `webhook_outbox` retry/DLQ |
| `src/campaigns.py` | Allowlisted campaign updates, variants, monotonic recipient state, timestamp-preserving totals |
| `src/api.py` | Authenticated HTTP API, per-client rate limiting, `Idempotency-Key`, artifacts/DLQ/timeline/outbox/RFC 8058 routes, OpenAPI 3.1 (26 paths), socket timeouts |
| `src/unsubscribe.py` | Stateless HMAC-SHA256 RFC 8058 one-click unsubscribe token signer/verifier and header builder |
| `src/mcp_server.py` | Zero-dependency JSON-RPC 2.0 MCP stdio server (`bob-mailer mcp`, 8 operational tools) |
| `src/sanitize.py` | `HTMLParser`-based HTML sanitizer, header/address/attachment boundary checks |
| `src/template_artifacts.py` | Immutable compiled-template contract, canonical SHA-256, SQLite trigger immutability |
| `src/audit.py` | Colocated WAL SQLite audit logger wired into API and Worker |
| `src/health.py` | Component health checks (bounded 2s DNS check, `schema_version`), Prometheus counters & labeled histograms |

## Key documentation

- [README.md](README.md) — overview, quick commands, and repository map
- [docs/API-REFERENCE.md](docs/API-REFERENCE.md) — complete v3 HTTP API contract (+ live `GET /api/openapi.json`)
- [docs/DEPLOYMENT-OPERATIONS.md](docs/DEPLOYMENT-OPERATIONS.md) — OrbStack/Docker Compose, TLS proxy, backups, rollback
- [docs/SECURITY-THREAT-MODEL.md](docs/SECURITY-THREAT-MODEL.md) — STRIDE control matrix & residual risks
- [docs/ARCHITECTURE-DECISIONS.md](docs/ARCHITECTURE-DECISIONS.md) — ADRs vs open-source peers
- [docs/PROVIDER-ADAPTER-GUIDE.md](docs/PROVIDER-ADAPTER-GUIDE.md) — how to add a compliant `EmailProvider`
- [docs/WEBHOOK-OPERATIONS.md](docs/WEBHOOK-OPERATIONS.md) — signed webhooks & durable outbox operations
- [docs/CAPABILITIES.md](docs/CAPABILITIES.md) — verified local vs live operational gate ledger

## Change discipline

1. Read the current implementation and tests before editing.
2. Preserve migration compatibility for existing SQLite rows and legacy `ZEPOMAIL_*` env aliases.
3. Add a focused regression test in `tests/test_v3_contracts.py` for every state, security, or provider invariant changed.
4. Preserve immutable `TemplateArtifact v1` provenance on queued jobs; never resolve mutable templates at delivery time.
5. Run the complete local gate suite (`pytest`, `ruff`, `compileall`, `uv lock --check`, `pip-audit`) before claiming completion.
6. Inspect `git diff` for secrets and keep `.env`, databases, `.venv`, and logs untracked.

Avoid introducing Celery, Temporal, Redis, Postgres, or a frontend framework without measured workload pressure.

**जय श्री कृष्ण · सर्वम् कृष्णार्पणम्**
