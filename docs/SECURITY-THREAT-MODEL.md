# BOB Mailer v3 — Security Threat Model

Status: v3.1 baseline (aligned with live controls in `src/`)

This document summarizes BOB Mailer's trust boundaries, STRIDE threat mitigations, secret-handling discipline, and explicit residual risks.

---

## 1. Trust Boundaries

1. **Untrusted Caller / Agent Input -> API & Queue Boundary** (`src/api.py`, `src/sanitize.py`, `src/queue.py`)
2. **Untrusted External Provider Callback -> Signed Webhook Ingress** (`src/webhooks.py`, `POST /api/webhooks/zeptomail`)
3. **Authoring Plane -> Compiled Template Artifact v1 Boundary** (`src/template_artifacts.py`, SQLite trigger `prevent_template_artifact_rewrite`)
4. **Local Process -> External Provider API / SMTP Relay** (`src/sender.py`, `src/providers_smtp.py`)
5. **Host Environment -> Secrets & Persistent SQLite Volume** (`.env`, `/data/bob_mailer.db`, `/data/bob_mailer_audit.db`)

---

## 2. STRIDE Control Matrix

| Threat Category | Concrete Attack Vector | Implemented Mitigation | Code Location |
|---|---|---|---|
| **Spoofing** | Forged ZeptoMail webhook events | `producer-signature` HMAC-SHA256 verification over URL-decoded `data=` payload with constant-time `hmac.compare_digest` and timestamp freshness window (`WEBHOOK_SIGNATURE_TTL_SECONDS`, default 300s). Legacy raw-body HMAC fallback is disabled by default (`WEBHOOK_ALLOW_LEGACY_SIGNATURE=False`). | `src/webhooks.py` |
| **Spoofing** | Unauthorized API access / token brute force | Closed-by-default Bearer / `X-API-Key` auth with `secrets.compare_digest`. Fail-closed `503 AUTH_NOT_CONFIGURED` if token missing. `bob-mailer serve` refuses non-loopback or `production` start with placeholder or `<24`-char tokens. | `src/api.py`, `src/supervisor.py` |
| **Tampering** | Mutating a queued job's template identity or HTML hash | All-or-none `TemplateArtifactReference` validation + repository check + SQLite `BEFORE UPDATE` trigger `prevent_template_artifact_rewrite`. | `src/template_artifacts.py`, `src/database.py` |
| **Tampering / Injection** | XSS, event-handler injection, obfuscated `javascript:` URLs in email HTML | Token-level `HTMLParser` sanitizer drops dangerous tag subtrees (`script`, `iframe`, `svg`, `object`, `embed`, `form`, etc.), removes all `on*` and `srcdoc` attributes, unescapes HTML entities + strips whitespace before blocking `javascript:`, `vbscript:`, and active `data:` URLs. | `src/sanitize.py` |
| **Tampering / Injection** | SMTP/MIME header injection via `to`, `subject`, `from_email`, `reply_to`, `from_name`, `client_reference` | Control characters rejected on addresses and header text; CR/LF replaced cleanly with spaces in subjects; strict address format check; path traversal blocked on templates and attachment names; executable extensions blocked. | `src/sanitize.py`, `src/templates.py` |
| **Tampering / Injection** | Preview page XSS breakout | Preview `<iframe srcdoc>` is sandboxed (`sandbox=""`), and inline JSON escapes `</` and `<!--` to block `<script>` tag breakout. | `src/preview.py` |
| **Tampering / Injection** | SQL injection via campaign recipient status or dynamic queries | Strict status allowlists (`timestamp_fields`, `EVENT_COLUMNS`), fixed allowlisted update fields in `CampaignManager.update()`, and parameterized queries everywhere. | `src/campaigns.py`, `src/analytics.py`, `src/audit.py` |
| **Repudiation** | Disputing whether an email was queued, submitted, or delivered | Colocated SQLite `audit_log`, per-job `email_events` timeline, immutable `template_artifact_sha256`, provider `request_id`, and `webhook_receipts` deduplication ledger. | `src/audit.py`, `src/queue.py`, `src/database.py` |
| **Information Disclosure** | Secret leaks in logs, `repr(settings)`, Docker images, or git | `repr=False` on `zeptomail_api_key`, `api_auth_token`, `webhook_secret`, `ncert_api_key`, `smtp_password`; `.gitignore` & `.dockerignore` exclude `.env`, `*.db*`, and `archive/`; safe generic API error payloads never return tracebacks or credentials. | `src/config.py`, `src/api.py`, `.dockerignore` |
| **Denial of Service** | Oversized payloads, slowloris connections, unbounded pagination, retry storms | `API_MAX_BODY_BYTES` (413), per-socket handler `timeout`, query `limit`/`days` clamping (`1..500`), bounded `MAX_QUEUE_SIZE` (503), multi-window SQLite rate limiter, `retry=False` under worker (no 4×3 retry multiplication), fast-fail permanent 4xx. | `src/api.py`, `src/worker.py`, `src/database.py` |
| **Elevation of Privilege** | Container breakout or host filesystem access | Container runs as non-root `uid=10001(bob)` with write permissions restricted to `/data`; zero runtime code execution from templates (`StrictUndefined`, no remote fetches). | `Dockerfile`, `src/templates.py` |

---

## 3. Supply-Chain & PII Policy

- **Dependencies**: Exact pins in `pyproject.toml`, `requirements.txt`, and `uv.lock`, verified locally via `uv lock --check` and `pip-audit -r requirements.txt` (0 known CVEs on `urllib3==2.8.1`).
- **PII Minimization**: Webhook open/click events may carry recipient IP address and user agent. Retain analytics/audit tables only for your configured retention window (`JOB_RETENTION_DAYS`, `analytics.cleanup_old_events()`, `audit.cleanup()`), and avoid logging raw message HTML or tokens to stdout.
- **Secret Rotation**: Any token accidentally pasted into chat, terminal logs, or commits must be rotated immediately in the provider dashboard and replaced only in the untracked `0600` `.env` file.

---

## 4. Residual Risks & Planned Controls (v3.2)

- **Single Shared API Token**: Currently one `API_AUTH_TOKEN` grants full API access. Scoped, hashed multi-key auth (`send`, `read`, `admin`) and per-key API rate limiting are scheduled for v3.2.
- **No Built-In TLS**: `BOBAPIServer` intentionally serves loopback HTTP and delegates TLS termination to Caddy, nginx, or `cloudflared`. Never expose port `8080`/`8090` directly to the public internet without HTTPS.
- **Suppression Lookup Fail-Open**: `Worker._check_suppression()` currently logs and allows delivery if the suppression table query unexpectedly raises a SQLite error. High-compliance senders should convert this to fail-closed (retryable job failure) once desired.
