# BOB Mailer v3 — Capability and Evidence Ledger

This document distinguishes **local engineering proof** from **live operational proof**. “Implemented” means the code path exists; “verified locally” means the automated regression suite exercises the invariant; “live verified” means an executed external run produced recorded provider/runtime evidence.

## Verified local contracts

| Area | Evidence in v3 |
|---|---|
| Runtime & Supply Chain | Python `>=3.14,<3.15`, exact `uv.lock`, compile check, Ruff clean, `pip-audit` 0 known CVEs (`urllib3==2.8.1`) |
| Configuration & Guardrails | Pydantic settings, `repr=False` on all secrets (`zeptomail_api_key`, `api_auth_token`, `webhook_secret`, `ncert_api_key`, `smtp_password`), canonical `ZEPTOMAIL_*` + `SMTP_*` + legacy typo aliases, fail-fast placeholder-secret guardrails in `BOBSupervisor` |
| Queue & Idempotency | SQLite WAL/FK, versioned schema migrations (`PRAGMA user_version = 4`), atomic worker leases, stale recovery (`lease_cutoff=utc_now()`), caller `Idempotency-Key` dedup (`409` on payload conflict), per-job `email_events` timeline, DLQ listing & replay (`dlq list/replay`), FK-safe cleanup + rate-limit pruning, hot `sqlite3.backup()` |
| Retry & Suppression Semantics | Worker owns queue retries (`retry=False` to provider), fast-fails permanent 4xx (except 429), filters suppressions across `to`/`cc`/`bcc`, lowercases auto-suppressed bounces |
| Rate Limits | Atomic second/minute/hour/day SQLite windows; non-consuming `peek()` for health probes |
| Sanitization & Preview | `HTMLParser`-based HTML sanitizer blocking `on*` handlers and obfuscated URLs, header/address boundary checks, sandboxed `<iframe sandbox="">` preview + `<script>` breakout escaping |
| Templates & Provenance | Strict Jinja rendering, path-traversal safe names, immutable `TemplateArtifact v1` canonical SHA-256 + persisted `template_artifacts` registry (`GET/POST /api/artifacts`, `bob-mailer artifact`) enforced by Python repository + SQLite `BEFORE UPDATE` triggers |
| API, MCP & Agent Discovery | Loopback default, closed Bearer/`X-API-Key` auth, per-client sliding-window API rate limiting (`429 RATE_LIMITED` + `Retry-After: 60`), `X-Request-ID`, body limits, socket timeouts, bounded DNS health probe, `SIGTERM` teardown, CORS allowlist, live OpenAPI 3.1 (26 paths at `GET /api/openapi.json`), zero-dep JSON-RPC 2.0 MCP stdio server (`bob-mailer mcp`, 8 tools), Prometheus counters & valid labeled histograms |
| RFC 8058 Compliance | Stateless HMAC-SHA256 signed `List-Unsubscribe` / `List-Unsubscribe-Post: List-Unsubscribe=One-Click` headers + public `POST /api/unsubscribe/{token}` suppression, campaign, analytics, and audit wiring |
| Webhooks & Durable Outbox | ZeptoMail `producer-signature` HMAC-SHA256 + TTL (legacy fallback disabled by default), atomic `webhook_receipts` + durable `webhook_outbox` with scheduled exponential retry and `dead_letter` visibility (`GET /api/webhooks/outbox`) |
| Campaigns & Audit | Allowlisted campaign updates, variant persistence (`SUBJECT`/`CONTENT`/`SENDER`), monotonic recipient status & timestamp-preserving totals, colocated WAL SQLite `audit_log` wired into API and Worker |
| Multi-Provider Registry | `EmailProvider` protocol + registry shipping `ZeptoMailer` (`zeptomail`) and zero-dep stdlib `SMTPMailer` (`smtp`) + offline `Mailpit` dev Compose profile |
| Unified Runtime & Container | `bob-mailer serve` supervising API + Worker + Scheduler; non-root Python 3.14 `Dockerfile` + `docker-compose.yml` persistent volume deployment |

## Live-verified operational gates

- **Live ZeptoMail India Submission**: Verified end-to-end through the running OrbStack Docker container (`POST /api/queue/enqueue` -> Worker lease -> `https://api.zeptomail.in/v1.1/email`) returning HTTP `201 OK` and real provider `request_id` (`2518b.65066150d4660174.m1.0d253890-fa8a-11f1-bcb9-62df313bf14d.1a286f66a99`).
- **Gmail Primary Inbox Receipt**: Visually confirmed delivery to Primary Inbox (`bob-orbstack-live-1797560624`) with clean HTML rendering.
- **Supervised Container, Schema v4 Migration & Restart Persistence**: Verified non-root `uid=10001(bob)` execution, `APP_ENV=production`, `DEBUG=False`, 5/5 `HEALTHY` components, live Prometheus metrics, colocated audit log, SQLite job + audit persistence across `docker compose restart`, and zero-loss live upgrade from v3.1 to v3.2 (`PRAGMA user_version = 4`, preserving `c3d2eddc-794a-4c78-b3f0-cf987515d26a`).
- **Offline Mailpit SMTP E2E**: Verified isolated `docker-compose.dev.yml` (`EMAIL_PROVIDER=smtp` -> `axllent/mailpit:latest`): `Idempotency-Key` replay (`X-Idempotent-Replayed: true`), `409 IDEMPOTENCY_CONFLICT`, worker submission (`['enqueued', 'processing', 'submitted']`), and Mailpit REST API capture with `X-BOB-Client-Reference`.

## Remaining external operational gates

- **Public HTTPS Webhook Round Trip**: Exposing `127.0.0.1:8090` behind Caddy/nginx/`cloudflared`, registering `https://<domain>/api/webhooks/zeptomail` + `WEBHOOK_SECRET` in ZeptoMail, and evidencing a live signed provider callback + duplicate replay.
- **Off-Host Backup Schedule**: Scheduling `bob-mailer backup` or Litestream WAL replication to off-host storage.
- **Token Hygiene**: Rotating any provider Send Mail Token previously pasted in chat/logs.

## Explicitly not claimed in v3

- Exactly-once delivery to an external mailbox (local enqueue is idempotent with `Idempotency-Key`; external HTTP POSTs remain at-least-once unless the upstream provider supports idempotency keys).
- Multi-node horizontal SQLite clustering, multi-tenant OAuth/JWT, or a Mautic-style CRM dashboard.

See [V3-ARCHITECTURE-RESEARCH.md](V3-ARCHITECTURE-RESEARCH.md), [ARCHITECTURE-DECISIONS.md](ARCHITECTURE-DECISIONS.md), and [DEPLOYMENT-OPERATIONS.md](DEPLOYMENT-OPERATIONS.md) for architecture and ops details.
