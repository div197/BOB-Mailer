# BOB Mailer v3 — HTTP API Reference

Status: current v3 contract (authoritative over historical `archive/API-REFERENCE.md`)

BOB Mailer exposes an authenticated, agent-first JSON HTTP API backed by Python's standard library `ThreadingHTTPServer`. Machine-readable OpenAPI 3.1 metadata is served live at `GET /api/openapi.json`.

---

## Base URL & Authentication

- **Local direct run**: `http://127.0.0.1:8080` (`bob-mailer serve` / `bob-mailer api`)
- **Docker / OrbStack default**: `http://127.0.0.1:8090` (`BOB_HOST_PORT=8090` -> container `8080`), or `http://bob-mailer.orb.local:8080`

### Auth Rules

| Route Class | Paths | Authentication |
|---|---|---|
| Public probes & schema | `GET /api/health/live`, `GET /api/health/ready`, `GET /api/version`, `GET /api/openapi.json` | None |
| Provider webhook ingress | `POST /api/webhooks/zeptomail` | ZeptoMail `producer-signature` HMAC-SHA256 + TTL (no API Bearer token) |
| All other operational routes | `/api/health`, `/api/send*`, `/api/queue/*`, `/api/analytics`, `/api/campaigns*`, `/api/webhooks/outbox`, `/api/metrics` | `Authorization: Bearer <API_AUTH_TOKEN>` **or** `X-API-Key: <API_AUTH_TOKEN>` |

When `API_AUTH_REQUIRED=True` and `API_AUTH_TOKEN` is unset, operational routes fail closed with `503 AUTH_NOT_CONFIGURED`.

### Common Headers & Envelopes

- Every response includes `X-Request-ID` (echoes a safe caller `X-Request-ID` or generates a UUIDv4).
- Body size is bounded by `API_MAX_BODY_BYTES` (default `1,000,000` bytes; excess returns `413 BODY_TOO_LARGE`).
- Standard error envelope:

```json
{
  "success": false,
  "error": {
    "message": "Authentication required",
    "code": "UNAUTHORIZED"
  }
}
```

---

## Health, Metadata & Metrics

### `GET /api/health/live` (Public)
Returns `200 {"status": "ok"}`.

### `GET /api/health/ready` (Public)
Returns `200` when ready or `503` when unhealthy, with per-component checks (`database`, `api`, `queue`, `rate_limiter`).

### `GET /api/health?detailed=true` (Authenticated)
Returns full component latencies, uptime, system info, and read-only template count (`templates`).

### `GET /api/version` (Public)
Returns release version, codename (`Stithaprajna`), and package identity.

### `GET /api/openapi.json` (Public)
Returns the OpenAPI 3.1.0 JSON schema for agent discovery and SDK generation.

### `GET /api/metrics` (Authenticated)
Returns Prometheus text exposition (`text/plain; charset=utf-8`), including `bob_mailer_api_requests_total`, `bob_mailer_emails_submitted_total`, `bob_mailer_emails_failed_total`, and `bob_mailer_emails_suppressed_total`.

---

## Durable Queue & Dead-Letter Operations

### `POST /api/queue/enqueue` (Authenticated)
Validates and sanitizes the message, checks queue capacity, optionally deduplicates via `Idempotency-Key`, and persists an `EmailJob` (`pending` or `scheduled`).

**Headers:**
- `Authorization: Bearer <token>`
- `Content-Type: application/json`
- `Idempotency-Key: <1..128 non-whitespace chars>` *(optional; deduplicates retries for `IDEMPOTENCY_TTL_SECONDS`, default 24h)*

**Request Body:**
```json
{
  "to": ["user@example.com"],
  "cc": [],
  "bcc": [],
  "reply_to": "support@yourdomain.com",
  "subject": "Order #1234 confirmed",
  "html": "<p>Your order is confirmed.</p>",
  "text": "Your order is confirmed.",
  "priority": 3,
  "scheduled_at": "2026-12-18T12:00:00+00:00",
  "client_reference": "order-1234",
  "template_artifact_id": "order-confirmed",
  "template_artifact_revision": 1,
  "template_artifact_sha256": "<64-hex-sha256>",
  "tags": ["transactional"],
  "metadata": {"order_id": "1234"}
}
```

**Responses:**
- `200 OK`: `{ "success": true, "data": { "job_id": "...", "status": "pending", "idempotent_replayed": false, "template_artifact_id": "...", ... } }`
- `200 OK` + header `X-Idempotent-Replayed: true`: same `Idempotency-Key` and identical payload returned existing job without creating a duplicate.
- `409 Conflict` (`IDEMPOTENCY_CONFLICT`): same `Idempotency-Key` reused with a different request payload.
- `400 Bad Request` (`INVALID_QUEUE_REQUEST`): invalid recipient, subject, content, attachment, or partial artifact tuple.
- `503 Service Unavailable` (`QUEUE_FULL`): active queue at `MAX_QUEUE_SIZE`.

### `GET /api/queue/stats` (Authenticated)
Returns job counts by status, `total_jobs`, `today_created`, and `last_hour_completed`.

### `GET /api/queue/jobs?status=<status>&limit=50&offset=0` (Authenticated)
Lists jobs ordered by `created_at DESC` (`limit` clamped to `1..500`).

### `GET /api/queue/jobs/:job_id` (Authenticated)
Returns full job state including `status`, `retries`, `created_at`, `started_at`, `submitted_at`, `completed_at`, provider `request_id`, `error`, and immutable `template_artifact_*` provenance.

### `GET /api/queue/jobs/:job_id/events` (Authenticated)
Returns the ordered per-job lifecycle timeline from `email_events` (`enqueued`, `processing`, `submitted`, `retried`, `failed`, `cancelled`, `replayed`, plus correlated webhook events `delivered`, `opened`, `clicked`, `bounced`, `complained`, `unsubscribed`).

### `DELETE /api/queue/jobs/:job_id` (Authenticated)
Cancels a `pending` or `scheduled` job (`400` if already processing or terminal).

### `GET /api/queue/dlq?limit=50&offset=0` (Authenticated)
Lists permanently failed (dead-letter) jobs with retry counts and terminal error messages.

### `POST /api/queue/jobs/:job_id/retry` (Authenticated)
Replays a permanently failed (`failed`) dead-letter job back to `pending` (`retries=0`), appends a `replayed` timeline event, and returns `200`.

---

## Direct Provider Submission

> [!NOTE]
> Direct `/api/send` bypasses the durable queue and calls the active `EmailProvider` synchronously. Prefer `POST /api/queue/enqueue` with `Idempotency-Key` for resilient application and agent workloads.

### `POST /api/send` (Authenticated)
Submits one email immediately and returns `{ "request_id": "...", "status_code": 201 }`.

### `POST /api/send/batch` (Authenticated)
Submits a list of `recipients` (strings or per-recipient dicts) and returns `{ "total", "successful", "failed", "results" }`.

---

## Analytics, Campaigns & Webhooks

| Method & Path | Auth | Purpose |
|---|---|---|
| `GET /api/analytics?days=7` | Bearer / Key | Period totals & delivery/open/click/bounce rates (`days=0` = today UTC only; max `3650`) |
| `GET /api/campaigns?limit=50&offset=0` | Bearer / Key | List campaigns |
| `POST /api/campaigns` | Bearer / Key | Create draft campaign (`name`, `subject`, `html_content`, `recipients`, etc.) |
| `GET /api/campaigns/:campaign_id` | Bearer / Key | Inspect campaign state, variants, and metrics |
| `POST /api/campaigns/:campaign_id/start` | Bearer / Key | Start draft/scheduled campaign and enqueue recipients |
| `POST /api/campaigns/:campaign_id/pause` | Bearer / Key | Pause running campaign and cancel unstarted queued jobs |
| `POST /api/campaigns/:campaign_id/resume` | Bearer / Key | Resume paused campaign and enqueue remaining pending recipients |
| `DELETE /api/campaigns/:campaign_id` | Bearer / Key | Delete non-running campaign |
| `POST /api/webhooks/zeptomail` | `producer-signature` | Signed ZeptoMail delivery/bounce/open/click/complaint ingress -> atomic receipt + durable `webhook_outbox` |
| `GET /api/webhooks/outbox` | Bearer / Key | Durable webhook callback outbox status counts (`pending`, `succeeded`, `dead_letter`, `total`) |
| `GET /api/artifacts` | Bearer / Key | List published immutable `TemplateArtifact v1` revisions |
| `POST /api/artifacts` | Bearer / Key | Build/validate and publish an immutable `TemplateArtifact v1` revision (`409` on conflicting content) |
| `GET /api/artifacts/:artifact_id?revision=N` | Bearer / Key | Inspect latest or specific published `TemplateArtifact v1` |
| `POST /api/unsubscribe/:token` | HMAC token (public) | RFC 8058 one-click unsubscribe (`application/x-www-form-urlencoded`, body `List-Unsubscribe=One-Click`) -> suppresses email & updates campaign/analytics |

Operational routes are also protected by a per-client sliding-window limiter (`API_RATE_LIMIT_PER_MINUTE`, default `120`; returns `429 RATE_LIMITED` + `Retry-After: 60`; probes, signed webhooks, and RFC 8058 unsubscribe are exempt).

---

## Quick `curl` Examples

```bash
# Public liveness probe
curl -s http://127.0.0.1:8090/api/health/live

# Idempotent durable enqueue
curl -s -X POST http://127.0.0.1:8090/api/queue/enqueue \
  -H "Authorization: Bearer $API_AUTH_TOKEN" \
  -H "Idempotency-Key: invoice-2026-0001" \
  -H "Content-Type: application/json" \
  -d '{
    "to": ["recipient@example.com"],
    "subject": "Invoice #0001",
    "html": "<p>Your invoice is attached.</p>",
    "client_reference": "invoice-0001"
  }'

# Inspect per-job lifecycle timeline
curl -s -H "Authorization: Bearer $API_AUTH_TOKEN" \
  http://127.0.0.1:8090/api/queue/jobs/<JOB_ID>/events
```
