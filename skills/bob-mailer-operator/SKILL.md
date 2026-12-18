---
name: bob-mailer-operator
description: Operate BOB Mailer safely as a sovereign, local-first transactional email runtime over MCP (`bob-mailer mcp`), CLI, or authenticated REST API. Use when an agent must inspect queue health, enqueue idempotent transactional emails, verify job timelines, diagnose and replay dead-letter jobs, audit immutable Template Artifact v1 revisions, inspect webhook outbox health, or run offline Mailpit smoke tests while enforcing strict recipient-consent, truth-boundary (`submitted != delivered`), and zero-secret guardrails.
---

# Operate BOB Mailer

Follow this operating protocol whenever acting through the `bob-mailer` MCP server, CLI, or REST API.

## 1. Ground the Runtime First

Before enqueueing, replaying, or diagnosing anything:

1. Call `bob_health_check` (or `GET /api/health?detailed=true`) and verify:
   - `database` is `healthy` and `schema_version >= 4`.
   - Active provider (`zeptomail` or `smtp`) is reachable and healthy.
2. Call `bob_queue_stats` (or `GET /api/queue/stats`) to observe pending backlog, leased jobs, submitted totals, and DLQ counts.
3. For offline testing or dry runs, prefer the zero-credential Mailpit stack (`docker compose -f docker-compose.dev.yml up -d --build`) before touching live provider credentials.

## 2. Enforce the Truth Boundary (`Submitted != Delivered`)

- Queue acceptance (`enqueued`) means the SQLite WAL job was persisted — **not** sent.
- Provider acceptance (`submitted` + `request_id` / `Message-ID`) means ZeptoMail HTTP `200`/`201` or SMTP `250 OK` accepted the payload — **not** that it reached the recipient's inbox.
- Never claim an email was **delivered**, **opened**, or **clicked** unless confirmed by a verified signed provider webhook or explicit user inspection.

## 3. Governed Outbound Sending & Idempotency

1. **Require Explicit Recipient Consent**: Never send unsolicited emails to external third-party addresses. Confirm recipient address, subject, and purpose with the user before triggering a live external send.
2. **Always Pass Deterministic Idempotency Keys**: Provide a stable `idempotency_key` (via MCP `bob_enqueue_email` or HTTP `Idempotency-Key` header) and `client_reference` on every enqueue so transient retries replay safely (`X-Idempotent-Replayed: true`) and conflicting payloads fail closed (`409 IDEMPOTENCY_CONFLICT`).
3. **Prefer Queueing Over Direct Send**: Use `bob_enqueue_email` / `POST /api/queue/enqueue` rather than direct `POST /api/send` so SQLite leases, rate limits, suppression filtering (`to`/`cc`/`bcc`), per-job timelines, and automatic retries protect the send.
4. **Preserve Immutable Template Provenance**: Inspect published immutable artifacts with `bob_list_artifacts` (`GET /api/artifacts`) and reference exact `(template_artifact_id, template_artifact_revision, template_artifact_sha256)` triples — never mutate published artifacts.

## 4. Safe Triage & DLQ Replay Protocol

When investigating failures:

1. Call `bob_list_dlq` (or `bob-mailer dlq list`) and inspect the recorded `error` reason on each failed job.
2. Call `bob_get_job` (`GET /api/queue/jobs/{job_id}/events`) to read the complete chronological timeline (`enqueued` → `processing` → `failed` / `submitted`).
3. Classify the failure **before** replaying:
   - **Permanent 4xx / invalid address / suppressed recipient**: Do **not** blindly replay; report the root cause to the user.
   - **Transient outage / resolved credential / fixed DNS**: Replay the specific job via `bob_replay_dlq` (`bob-mailer dlq replay <job_id>`).
4. Inspect `bob_webhook_outbox_stats` (`GET /api/webhooks/outbox`) to ensure downstream webhook callbacks are not accumulating in `dead_letter`.

## 5. Hard Security & Hygiene Rules

- **Zero Secret Leakage**: Never read, print, log, or commit `.env`, `ZEPTOMAIL_API_KEY`, `API_AUTH_TOKEN`, `WEBHOOK_SECRET`, `SMTP_PASSWORD`, or personal recipient lists.
- **No Unsanitized HTML Bypass**: Rely on BOB Mailer's `HTMLParser` sanitizer (`src/sanitize.py`); never disable validation or craft inline `<script>` / `javascript:` payloads.
- **Hot Backups Before Risky Operations**: Run `bob-mailer backup --output /data/backups/pre_op.db` before manual maintenance.

## Tool Surface Summary (`bob-mailer mcp`)

| MCP Tool | Read / Mutate | When to Use |
|---|---|---|
| `bob_health_check` | Read | Verify 5 component checks & SQLite `schema_version` |
| `bob_queue_stats` | Read | Check backlog, submitted rate, and DLQ counts |
| `bob_get_job` | Read | Inspect job status, `request_id`, artifact hash, and event timeline |
| `bob_list_dlq` | Read | Audit dead-lettered jobs and failure reasons |
| `bob_list_artifacts` | Read | Verify immutable `TemplateArtifact v1` revisions and SHA-256 digests |
| `bob_webhook_outbox_stats` | Read | Monitor durable webhook callback delivery & dead letters |
| `bob_enqueue_email` | Mutate | Enqueue sanitized, idempotent email (requires explicit user intent) |
| `bob_replay_dlq` | Mutate | Re-queue a dead-lettered job only after root-cause triage |
