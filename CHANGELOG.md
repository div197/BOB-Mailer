# Changelog

All notable changes to **BOB Mailer** (*Break Ordinary Boundaries*) are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.0.0] — *Stithaprajna* (2026-12-18)

### Security & Hardening
- Upgraded `urllib3` to `2.8.1` (`pip-audit`: `0` known vulnerabilities across all pinned dependencies).
- Replaced regex HTML sanitization with stdlib `HTMLParser` sanitizer blocking active tags, `on*` handlers, and obfuscated `javascript:`/`vbscript:`/`data:` URIs (`src/sanitize.py`).
- Sandboxed HTML email previews inside `<iframe sandbox="">` and escaped inline script JSON sequences (`src/preview.py`).
- Enforced closed Bearer / `X-API-Key` authentication on operational routes, loopback-only default (`127.0.0.1`), socket timeouts, body limits, `X-Request-ID` propagation, and fail-fast placeholder-secret startup guardrails (`src/api.py`, `src/supervisor.py`).
- Hardened ZeptoMail webhook ingress with HMAC-SHA256 `producer-signature` + TTL validation and disabled legacy timestamp-less signature fallback by default (`src/webhooks.py`).
- Added `repr=False` on all secret configuration fields (`zeptomail_api_key`, `api_auth_token`, `webhook_secret`, `ncert_api_key`, `smtp_password`) and colocated WAL SQLite audit logging (`src/config.py`, `src/audit.py`).

### Reliability, Providers & Compliance
- Added unified `BOBSupervisor` (`bob-mailer serve`) running API + Worker + Scheduler in one container with clean `SIGTERM` shutdown, non-root Python 3.14 `Dockerfile`, `docker-compose.yml`, and offline `Mailpit` `docker-compose.dev.yml`.
- Added ordered versioned SQLite schema migrations (`PRAGMA user_version = 4`), persisted `template_artifacts` registry with SQLite `BEFORE UPDATE` immutability triggers (`GET/POST /api/artifacts`, `bob-mailer artifact`), and hot online backups via `sqlite3.backup()` (`bob-mailer backup`).
- Added caller `Idempotency-Key` deduplication (`X-Idempotent-Replayed: true`, `409 IDEMPOTENCY_CONFLICT`), per-job `email_events` timeline (`GET /api/queue/jobs/:id/events`), and DLQ inspection & replay (`GET /api/queue/dlq`, `POST /api/queue/jobs/:id/retry`, `bob-mailer dlq`).
- Added durable `webhook_outbox` with atomic receipt commit, scheduled exponential backoff retries, `dead_letter` visibility (`GET /api/webhooks/outbox`).
- Added zero-dependency stdlib `SMTPMailer` registered as `"smtp"` alongside `"zeptomail"`, supporting Mailpit offline dev and standard SMTP relays (`src/providers_smtp.py`).
- Added stateless HMAC-SHA256 RFC 8058 one-click unsubscribe tokens, `List-Unsubscribe` / `List-Unsubscribe-Post` MIME header support, and public `POST /api/unsubscribe/{token}` wired to suppressions, campaigns, analytics, and audit (`src/unsubscribe.py`).
- Added zero-dependency JSON-RPC 2.0 MCP stdio server (`bob-mailer mcp`, 8 operational tools), live OpenAPI 3.1 spec (`GET /api/openapi.json`, 26 endpoints), per-client sliding-window API rate limiter (`429 RATE_LIMITED`), and bounded DNS health checks.

### Documentation & Public Release Readiness
- Added complete v3 engineering documentation suite: `API-REFERENCE.md`, `DEPLOYMENT-OPERATIONS.md`, `SECURITY-THREAT-MODEL.md`, `ARCHITECTURE-DECISIONS.md`, `PROVIDER-ADAPTER-GUIDE.md`, `BRAND.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CITATION.cff`, `AGENTS.md`, `THIRD_PARTY_NOTICES.md`, and cohesive visual assets in `docs/assets/`.
- Verified 60 automated contract tests, Ruff clean, compile check, 0 CVEs, offline Mailpit SMTP E2E, live ZeptoMail India HTTP `201` submission, Gmail Primary Inbox receipt, and zero-loss OrbStack container upgrades.

## [2.2.0] — *Ultimate Stable* (2026-01-26)
- Consolidated documentation (`CAPABILITIES.md`, `QUICKSTART.md`, `CLI-REFERENCE.md`) and archived legacy v1 notes.
- Added honest capability accounting separating working local paths from planned features.

## [2.0.0] — *Break Ordinary Boundaries* (2026-01)
- Introduced SQLite-backed priority queue, background worker daemon, token-bucket rate limiter, CLI commands, campaign manager, analytics, and ZeptoMail India API v1.1 integration.
