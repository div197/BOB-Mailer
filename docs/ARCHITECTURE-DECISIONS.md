# BOB Mailer — Architecture Decision Records (ADRs)

This file records the core architectural trade-offs behind BOB Mailer v3 and how they compare with open-source peers (`listmonk`, `Postal`, `useSend`, `MillionSend`, `Plunk`, `KumoMTA`, `Novu`, `Svix`, `Mailpit`).

---

## ADR-001: SQLite WAL Over External Postgres / Redis / RabbitMQ

- **Status**: Accepted
- **Context**: Self-hosted mail platforms like `Postal` (MariaDB + RabbitMQ), `useSend` (Postgres + Redis), and `Novu` (Postgres/Mongo + Redis/BullMQ) require 3–5 infrastructure services just to send transactional email.
- **Decision**: Persist jobs, atomic worker leases, multi-window rate limits, idempotency keys, webhook receipts/outbox, campaigns, and analytics in local SQLite configured with `WAL`, `busy_timeout=30000`, `synchronous=NORMAL`, and `foreign_keys=ON` (plus a colocated `bob_mailer_audit.db`).
- **Consequences**:
  - Single-container deployment (`docker compose up -d --build`) with zero broker ops and sub-millisecond local reads/writes.
  - Strictly single-host write topology; durable off-host recovery relies on `bob-mailer backup` (SQLite Online Backup API) or optional Litestream WAL streaming to S3/R2.
  - Migrate to Postgres/external broker only when measured write throughput exceeds single-node SQLite capacity.

---

## ADR-002: Unified Single-Process Supervisor (`bob-mailer serve`)

- **Status**: Accepted
- **Context**: Running `api`, `worker`, and `scheduler` as three separate commands complicates single-host Docker/systemd deployment and leads to orphaned queues when operators start only the API.
- **Decision**: Provide `src/supervisor.py` (`BOBSupervisor` / `bob-mailer serve`) to coordinate API, Worker, and Scheduler under one `SIGINT`/`SIGTERM`-handled process while retaining individual subcommands (`api`, `worker`, `scheduler`) for debugging or split-process hosts.
- **Consequences**:
  - True one-command local and container startup with clean PID 1 signal delivery (`docker stop` exits `0`).
  - Enforces fail-fast placeholder-secret guardrails before binding non-loopback or running in `production`.

---

## ADR-003: Immutable `TemplateArtifact v1` Over Runtime JSX / Mutable Templates

- **Status**: Accepted
- **Context**: Allowing live workers to re-render mutable template files or invoke a Node/Next.js authoring runtime (such as React Email / Emailcn) at send time couples delivery reliability to authoring changes and cross-language runtimes.
- **Decision**: Define a frozen Pydantic contract (`src/template_artifacts.py`) carrying canonical content SHA-256, compiled HTML/text, and declared variables, enforced by both repository checks and SQLite trigger `prevent_template_artifact_rewrite`.
- **Consequences**:
  - Any authoring tool (Markdown/Jinja, React Email, Emailcn, MJML) can compile to `TemplateArtifact v1` offline without touching the Python delivery core.
  - Queued jobs carry cryptographic provenance of exactly what was approved for delivery.

---

## ADR-004: Zero-Framework Stdlib HTTP Server & `HTMLParser` Sanitizer

- **Status**: Accepted
- **Context**: Pulling in FastAPI/uvicorn/bleach/Celery expands CVE exposure and dependency churn for a compact control plane.
- **Decision**: Use Python 3.14's `ThreadingHTTPServer` (with explicit body limits, socket timeouts, `SIGTERM` teardown, and generated OpenAPI 3.1 JSON) and `html.parser.HTMLParser` for token-level HTML sanitization.
- **Consequences**:
  - Minimal 8-package runtime dependency graph pinned in `uv.lock` with 0 `pip-audit` CVEs.
  - Not intended as an internet-facing TLS edge; always place behind Caddy, nginx, or `cloudflared` for public ingress.

---

## ADR-005: At-Least-Once Queue + Caller `Idempotency-Key` + Durable Webhook Outbox

- **Status**: Accepted
- **Context**: Network timeouts between an AI agent and BOB Mailer—or between BOB Mailer and an external email provider—make naive "exactly-once" claims false. Meanwhile, claiming a webhook receipt before running callbacks without durable retry risks dropping analytics/campaign updates on transient errors.
- **Decision**:
  - Atomic `BEGIN IMMEDIATE` SQLite leases provide single-owner processing locally.
  - `Idempotency-Key` header + canonical request SHA-256 ledger (`idempotency_keys`) eliminates duplicate job creation on caller retries (`409` on payload conflict).
  - `Worker` passes `retry=False` to providers so retries are owned strictly by the durable queue (fast-failing permanent 4xx, backing off transient 5xx/429).
  - Verified webhooks commit `webhook_receipts` and `webhook_outbox` atomically, retrying failed callbacks via `Scheduler` with dead-letter visibility.
- **Consequences**:
  - Eliminates double-enqueue agent storms, worker retry multiplication, and silent webhook callback loss while staying honest that external HTTP POSTs remain at-least-once unless the upstream provider also supports idempotency keys.

---

## ADR-006: Provider-Neutral Registry (`EmailProvider`) Over Single-Vendor Coupling

- **Status**: Accepted
- **Context**: Locking queue, worker, and API code directly to ZeptoMail prevents offline local testing and forces rewrites when adding SMTP, SES, Postmark, or Resend.
- **Decision**: Route all delivery through `src/providers.py` (`EmailProvider` protocol + `provider_registry`), shipping both `ZeptoMailer` (`zeptomail`) and stdlib `SMTPMailer` (`smtp`, paired with `Mailpit` in `docker-compose.dev.yml`).
- **Consequences**:
  - Full offline visual E2E testing without API keys, plus clean migration path to Postal, KumoMTA, Postfix, or SES SMTP.

---

## ADR-007: Local Reproducible `uv` Release Gates Over GitHub Actions

- **Status**: Accepted
- **Context**: Repository policy intentionally avoids `.github/workflows` CI YAML maintenance.
- **Decision**: Enforce release quality through deterministic local `uv` commands (`uv lock --check`, `pytest`, `ruff`, `compileall`, `pip-audit`, and secret-surface diff review).
- **Consequences**:
  - Fast, offline-reproducible verification with exact Python 3.14 lockfile guarantees; requires developer discipline to run all gates before tagging/deploying.
