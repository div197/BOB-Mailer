<p align="center">
  <img src="docs/assets/bob-mailer-banner.webp" alt="BOB Mailer — Sovereign Transactional Email Runtime in one SQLite-backed container" width="100%">
</p>

<h1 align="center">BOB Mailer</h1>

<p align="center">
  <strong>Sovereign Transactional Email Runtime in One SQLite-Backed Container</strong><br>
  <em>Idempotent queue, immutable template artifacts, signed webhooks, RFC 8058 one-click unsubscribe, OpenAPI 3.1 &amp; native MCP tools — zero Redis, zero Celery, zero external brokers.</em><br>
  <sub>Created at <a href="https://abcsteps.com/"><strong>AI Engineering School — ABCsteps.com</strong></a> by <a href="https://github.com/div197"><strong>Divyanshu Singh Chouhan (@div197)</strong></a></sub>
</p>

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/release-v3.0.0_Stithaprajna-2563eb?style=flat-square" alt="Release v3.0.0 Stithaprajna"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111827?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.14-111827?style=flat-square" alt="Python 3.14">
  <a href="docs/DEPLOYMENT-OPERATIONS.md"><img src="https://img.shields.io/badge/Docker_%7C_OrbStack-1--Command-0f766e?style=flat-square" alt="Docker & OrbStack Ready"></a>
  <a href="docs/API-REFERENCE.md"><img src="https://img.shields.io/badge/OpenAPI-3.1_(26_Routes)-2563eb?style=flat-square" alt="OpenAPI 3.1 — 26 Routes"></a>
  <a href="#connect-ai-agents-mcp"><img src="https://img.shields.io/badge/MCP-8_Stdio_Tools-111827?style=flat-square" alt="MCP 8 Stdio Tools"></a>
  <a href="SECURITY.md"><img src="https://img.shields.io/badge/pip--audit-0_CVEs-059669?style=flat-square" alt="0 Known CVEs"></a>
  <a href="https://abcsteps.com/"><img src="https://img.shields.io/badge/AI%20Engineering%20School-ABCsteps.com-2563eb?style=flat-square" alt="AI Engineering School — ABCsteps.com"></a>
</p>

<p align="center">
  <a href="#get-started-in-60-seconds"><strong>Quick Start</strong></a> &nbsp;•&nbsp;
  <a href="#why-bob-mailer-is-different"><strong>Why BOB</strong></a> &nbsp;•&nbsp;
  <a href="#system-architecture"><strong>Architecture</strong></a> &nbsp;•&nbsp;
  <a href="#capability-map--delivery-contract"><strong>Capabilities</strong></a> &nbsp;•&nbsp;
  <a href="#connect-ai-agents-mcp"><strong>API &amp; MCP</strong></a> &nbsp;•&nbsp;
  <a href="#engineering-status--evidence-boundary"><strong>Verification</strong></a> &nbsp;•&nbsp;
  <a href="#the-bob-series-ecosystem"><strong>BOB Series</strong></a> &nbsp;•&nbsp;
  <a href="#documentation-map"><strong>Docs</strong></a>
</p>

---

**BOB Mailer** (*Break Ordinary Boundaries*) is a production-hardened, self-hosted transactional email runtime written in Python 3.14. It replaces fragile inline mail scripts and heavyweight Celery/Redis/RabbitMQ clusters with **one supervised container** backed by **SQLite WAL** (schema `v4`), strict `HTMLParser` sanitization, immutable SHA-256 template provenance, durable signed webhook processing, RFC 8058 one-click unsubscribe, and first-class OpenAPI 3.1 + MCP interfaces for developers and AI agents.

> In one line: **Validated request in, idempotent SQLite ledger + audited delivery out — with honest separation of `submitted` vs `delivered`.**

---

## Visual Reading Path

The three README visuals are intentionally split into three distinct jobs:

| Visual | Purpose |
|---|---|
| **Hero Banner** *(above)* | The product promise: one sovereign SQLite-backed container for reliable transactional email operations. |
| **System Architecture** *(below)* | The 5-stage runtime pipeline from Ingress & Guardrails through SQLite WAL `v4` & Supervisor to Egress & Proof. |
| **Capability Map** *(below)* | The 6 engineering pillars and delivery contract (`Submitted != Delivered`). |

---

## The 5 Ws

| Question | Answer |
|---|---|
| **What is it?** | A single-container transactional email runtime wrapping ZeptoMail and standard SMTP behind an authenticated REST API, CLI, SQLite WAL queue, signed webhook engine, and MCP stdio server. |
| **Who is it for?** | Backend engineers, indie founders, self-hosted SaaS teams, internal tooling builders, and autonomous AI agents that need auditable, non-duplicate email delivery. |
| **Why does it exist?** | Ad-hoc SDK calls drop messages on crashes, double-send on retries, mutate templates mid-flight, and confuse HTTP `200/201` submission with real inbox receipt. |
| **Where does it run?** | Locally via `uv`, offline with Docker Compose + Mailpit, or in production via `docker compose up -d --build` (OrbStack, Linux VPS, Docker Engine) behind Caddy/nginx/`cloudflared`. |
| **How does it work?** | `bob-mailer serve` supervises the API server, leased queue worker, and recovery scheduler against one WAL SQLite database (`PRAGMA user_version = 4`) plus a colocated audit ledger. |

---

## Why BOB Mailer Is Different

| Ad-Hoc Script / Heavy Stack | BOB Mailer v3 (*Stithaprajna*) |
|---|---|
| Direct provider call inside HTTP handler (drops on crash, duplicates on retry) | Atomic SQLite WAL leased queue + caller `Idempotency-Key` (`409` on payload conflict) |
| Requires Redis + Celery + Flower + Postgres just to send transactional email | **One non-root Python 3.14 container** (`bob-mailer serve`) with zero external brokers |
| Templates mutated silently after enqueue | Immutable `TemplateArtifact v1` SHA-256 locked by SQLite `BEFORE UPDATE` triggers |
| Regex HTML stripping (bypassable) & raw HTML previews | Stdlib `HTMLParser` sanitizer + `<iframe sandbox="">` preview escaping |
| Treats provider HTTP `200/201` as "delivered" | Explicit truth boundary: queue records `submitted`; signed webhooks record `delivered` |
| Hardcoded to one vendor SDK | Pluggable `EmailProvider` registry: **ZeptoMail** (India/US) + zero-dep stdlib **SMTP** / **Mailpit** |
| Manual scripts to test or integrate AI agents | Zero-key Mailpit dev stack, live **OpenAPI 3.1** (26 routes), and **8-tool MCP stdio server** |

---

## Get Started in 60 Seconds

### Option 1 — Offline Zero-Credential Dev Stack (Docker + Mailpit)

Test the complete API → SQLite queue → Worker → SMTP → rendered inbox pipeline with **zero API keys**:

```bash
git clone https://github.com/div197/BOB-Mailer.git
cd BOB-Mailer
docker compose -f docker-compose.dev.yml up -d --build
```

- **BOB Mailer Dev API**: `http://127.0.0.1:8091`
- **Mailpit Web Inbox**: `http://127.0.0.1:8025`

Send an idempotent test email into Mailpit:

```bash
curl -s -X POST http://127.0.0.1:8091/api/queue/enqueue \
  -H "Authorization: Bearer bob-local-dev-token-0123456789abcdef" \
  -H "Idempotency-Key: smoke-001" \
  -H "Content-Type: application/json" \
  -d '{
    "to": ["dev@example.com"],
    "subject": "BOB Mailer Offline Smoke Test",
    "html": "<h1>It works!</h1><p>Queued, leased, and delivered via SMTPMailer.</p>",
    "client_reference": "smoke-ref-001"
  }'
```

Open `http://127.0.0.1:8025` to inspect the captured message and headers, then tear down cleanly with `docker compose -f docker-compose.dev.yml down -v`.

---

### Option 2 — Production One-Command Container (ZeptoMail or SMTP)

```bash
cp .env.example .env && chmod 600 .env
# Set EMAIL_PROVIDER, provider credentials, API_AUTH_TOKEN, and WEBHOOK_SECRET in .env

docker compose up -d --build
```

- Exposes loopback-only API on `http://127.0.0.1:8090` (configurable via `BOB_HOST_PORT`), runs as non-root `uid=10001`, persists `/data/bob_mailer.db` + colocated `/data/bob_mailer_audit.db`, and refuses to boot with placeholder secrets.
- Verify health and OpenAPI schema:

```bash
curl -s http://127.0.0.1:8090/api/health/live
curl -s http://127.0.0.1:8090/api/openapi.json | head -c 300
```

---

### Option 3 — Local Python 3.14 Toolchain (`uv`)

<details>
<summary>Install locally and run the full verification gate suite</summary>

```bash
uv sync --extra dev
uv lock --check
uv run --frozen --extra dev pytest -v
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv run --frozen --extra dev pip-audit -r requirements.txt
docker compose config --quiet
docker compose -f docker-compose.dev.yml config --quiet
```

Start the unified runtime locally:

```bash
uv run --frozen bob-mailer serve --host 127.0.0.1 --port 8080
```
</details>

---

## System Architecture

<p align="center">
  <img src="docs/assets/bob-mailer-architecture.webp" alt="BOB Mailer — 5-Stage End-to-End Delivery Pipeline Architecture" width="100%">
</p>

Every email flows through five strictly separated stages inside one process supervisor (`bob-mailer serve`):

1. **Ingress**: CLI (`bob-mailer`), Bearer/`X-API-Key` REST API, 8-tool JSON-RPC 2.0 MCP stdio server (`bob-mailer mcp`), and HMAC-signed ZeptoMail webhook ingress.
2. **Guardrails**: Stdlib `HTMLParser` XSS sanitization, recipient/header boundary validation, caller `Idempotency-Key` SHA-256 deduplication (`409 IDEMPOTENCY_CONFLICT` on mismatched payloads), sliding-window API rate limiting (`429 RATE_LIMITED`), and `X-Request-ID` tracing.
3. **Durable Core (SQLite WAL `v4`)**: Single-owner atomic job leases, per-job `email_events` timeline, persisted `template_artifacts` registry with `BEFORE UPDATE` immutability triggers, atomic `webhook_receipts` + durable `webhook_outbox` with dead-letter visibility, and a colocated SQLite audit ledger (`*_audit.db`).
4. **Supervisor (`BOBSupervisor`)**: Coordinates the HTTP API server, asynchronous queue worker (queue-owned retries, permanent 4xx fast-fail, `to`/`cc`/`bcc` suppression enforcement), recovery scheduler (stale-lease recovery, campaign triggers, outbox retry, FK-safe cleanup), and hot online SQLite backups (`bob-mailer backup`).
5. **Egress & Proof**: Provider-neutral `EmailProvider` registry (`ZeptoMailer` + stdlib `SMTPMailer`), stateless HMAC-SHA256 RFC 8058 one-click unsubscribe (`POST /api/unsubscribe/{token}`), live OpenAPI 3.1 (`GET /api/openapi.json`), and Prometheus metrics (`GET /api/metrics`).

---

## Capability Map & Delivery Contract

<p align="center">
  <img src="docs/assets/bob-mailer-capabilities.webp" alt="BOB Mailer — Capability Map and Delivery Contract" width="100%">
</p>

### Core Contract: `Submitted != Delivered`

- When a worker dispatches a job and receives HTTP `200`/`201` (ZeptoMail) or SMTP `250 OK` (SMTP relay), BOB Mailer records **`submitted`** plus the provider's `request_id`/`Message-ID`.
- Real mailbox **`delivered`**, **`bounced`**, **`opened`**, **`clicked`**, **`complained`**, or **`unsubscribed`** states are recorded only when verified via signed provider webhooks or RFC 8058 one-click unsubscribe callbacks.

---

## Connect AI Agents (MCP)

BOB Mailer ships a **zero-dependency JSON-RPC 2.0 MCP server** over stdio (`bob-mailer mcp`) so Claude Code, Codex, Antigravity, Cursor, and Gemini CLI can safely operate email infrastructure without custom glue code.

Add to your MCP client configuration:

```json
{
  "mcpServers": {
    "bob-mailer": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/BOB-Mailer", "--frozen", "bob-mailer", "mcp"]
    }
  }
}
```

**8 Built-In MCP Tools**:

| Tool | Purpose |
|---|---|
| `bob_health_check` | Component health status + SQLite `schema_version` |
| `bob_queue_stats` | Live pending, leased, submitted, failed, and DLQ counts |
| `bob_enqueue_email` | Enqueue sanitized email with optional `idempotency_key` & `client_reference` |
| `bob_get_job` | Fetch job state plus full `email_events` timeline |
| `bob_list_dlq` | Inspect failed/dead-lettered jobs and failure reasons |
| `bob_replay_dlq` | Re-queue a dead-lettered job cleanly |
| `bob_list_artifacts` | List published immutable `TemplateArtifact v1` revisions |
| `bob_webhook_outbox_stats` | Inspect durable webhook callback outbox health & dead letters |

For HTTP-based agents and SDK generators, machine-readable OpenAPI 3.1 documentation is committed in [docs/openapi.json](docs/openapi.json) and served live at `GET /api/openapi.json` (26 paths).

**Portable Agent Skill & MCP Registry Manifest**:
- **[`skills/bob-mailer-operator/SKILL.md`](skills/bob-mailer-operator/SKILL.md)** — Portable agent skill encoding the `Submitted != Delivered` truth boundary, deterministic `Idempotency-Key` rules, DLQ triage protocol, and zero-secret guardrails for Claude Code, Codex, Antigravity, Cursor, and Gemini CLI.
- **[`server.json`](server.json)** — Official MCP Registry manifest (`io.github.div197/bob-mailer`).
- **[`docs/AGENT-INTEGRATIONS.md`](docs/AGENT-INTEGRATIONS.md)** — Copy-paste setup for Antigravity, Claude Code, Claude Desktop, Codex, Cursor, Gemini CLI, Windsurf, and Docker `exec`.

See [docs/API-REFERENCE.md](docs/API-REFERENCE.md) and [docs/CLI-REFERENCE.md](docs/CLI-REFERENCE.md).

---

## Engineering Status & Evidence Boundary

BOB Mailer enforces a strict separation between **local automated proof** and **live external operational proof** (tracked in [docs/CAPABILITIES.md](docs/CAPABILITIES.md)):

| Boundary | Verified Status |
|---|---|
| **Local Automated Suite** | **61 / 61 `pytest` contracts passing**, `ruff check` clean, `compileall` clean, `uv lock --check` clean, `pip-audit` **0 known CVEs**, Compose configs valid, `bob-mailer mcp` stdio smoke test passing. |
| **Offline Mailpit SMTP E2E** | **Verified** via `docker-compose.dev.yml`: `Idempotency-Key` replay (`X-Idempotent-Replayed: true`), `409 IDEMPOTENCY_CONFLICT`, `['enqueued', 'processing', 'submitted']` timeline, and Mailpit REST API capture with `X-BOB-Client-Reference`. |
| **Live Production Runtime** | **Verified** on OrbStack Docker (`uid=10001`, `APP_ENV=production`, `5/5` healthy components, `PRAGMA user_version = 4`, zero-loss persistence across restarts and v3.1 → v3.2 upgrade), live ZeptoMail India HTTP `201` submission with real `request_id`, and visual Gmail Primary Inbox receipt. |
| **Operator-Specific External Gates** | Public HTTPS webhook reverse proxy + ZeptoMail dashboard webhook registration, scheduled off-host `bob-mailer backup` runs, and provider token rotation remain deployment-time operator tasks. |
| **Explicitly Not Claimed** | Multi-node horizontal SQLite clustering, multi-tenant OAuth/JWT SaaS billing, or a visual drag-and-drop CRM UI. |

---

## Documentation Map

| Guide | What It Covers |
|---|---|
| [docs/QUICKSTART.md](docs/QUICKSTART.md) | 5-minute local, offline Mailpit, and Docker setup |
| [docs/API-REFERENCE.md](docs/API-REFERENCE.md) | All 26 REST endpoints, auth, idempotency, rate limits, RFC 8058 & [docs/openapi.json](docs/openapi.json) |
| [docs/AGENT-INTEGRATIONS.md](docs/AGENT-INTEGRATIONS.md) | MCP client configs (Antigravity, Claude, Codex, Cursor, Gemini CLI, Docker) & [Agent Skill](skills/bob-mailer-operator/SKILL.md) |
| [docs/CLI-REFERENCE.md](docs/CLI-REFERENCE.md) | Every `bob-mailer` command (`serve`, `mcp`, `dlq`, `artifact`, `backup`, `enqueue`, `test`, ...) |
| [docs/DEPLOYMENT-OPERATIONS.md](docs/DEPLOYMENT-OPERATIONS.md) | Docker/OrbStack, Caddy/nginx/`cloudflared` HTTPS, hot backups, rollback |
| [docs/WEBHOOK-OPERATIONS.md](docs/WEBHOOK-OPERATIONS.md) | Signed ZeptoMail webhook ingress, replay protection, durable outbox |
| [docs/SECURITY-THREAT-MODEL.md](docs/SECURITY-THREAT-MODEL.md) | STRIDE control matrix, sanitization, preview sandboxing, residual risks |
| [docs/ARCHITECTURE-DECISIONS.md](docs/ARCHITECTURE-DECISIONS.md) | ADRs explaining trade-offs vs Listmonk, Postal, KumoMTA, Resend & Celery |
| [docs/PROVIDER-ADAPTER-GUIDE.md](docs/PROVIDER-ADAPTER-GUIDE.md) | How to implement and register a new `EmailProvider` (SES, Postmark, Resend, Mailgun) |
| [docs/CAPABILITIES.md](docs/CAPABILITIES.md) | Honest capability & verification evidence ledger |
| [docs/BRAND.md](docs/BRAND.md) | Product positioning, visual system, and repository metadata guide |
| [docs/CASE-STUDY-EMPLOYMENT-VERIFICATION.md](docs/CASE-STUDY-EMPLOYMENT-VERIFICATION.md) | Production workflow case study using immutable templates & audit provenance |

---

## Frequently Asked Questions

<details>
<summary><strong>Why SQLite WAL instead of Redis + Celery + Postgres?</strong></summary>

Most transactional email workloads for indie SaaS products, internal tools, and AI agent backends process hundreds to tens of thousands of emails per day — well within a single WAL-mode SQLite file's throughput. Eliminating external brokers removes 4 moving containers, gives atomic transactional enqueue + idempotency + outbox commits, and makes point-in-time hot backups a single command (`bob-mailer backup`). See [docs/ARCHITECTURE-DECISIONS.md](docs/ARCHITECTURE-DECISIONS.md).
</details>

<details>
<summary><strong>Does BOB Mailer lock me into ZeptoMail?</strong></summary>

No. Application code talks only to the provider-neutral `EmailProvider` registry (`src/providers.py`). BOB Mailer ships with both `zeptomail` (ZeptoMail India/US HTTP API) and `smtp` (zero-dependency stdlib SMTP for Mailpit, Postal, KumoMTA, Postfix, or Amazon SES SMTP), and adding any HTTP provider takes one small adapter file — see [docs/PROVIDER-ADAPTER-GUIDE.md](docs/PROVIDER-ADAPTER-GUIDE.md).
</details>

<details>
<summary><strong>Why does this repository intentionally not use GitHub Actions?</strong></summary>

All release verification gates (`uv lock --check`, `pytest`, `ruff`, `compileall`, `pip-audit`, Docker Compose validation) run deterministically and offline on the developer's machine in under 20 seconds with zero cloud CI lock-in or secret exposure. See [CONTRIBUTING.md](CONTRIBUTING.md).
</details>

<details>
<summary><strong>How does BOB Mailer satisfy Gmail/Yahoo RFC 8058 bulk-sender requirements?</strong></summary>

`src/unsubscribe.py` generates stateless HMAC-SHA256 signed `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click` headers, forwarded natively by both `ZeptoMailer` (`mime_headers`) and `SMTPMailer`. Inbound `POST /api/unsubscribe/{token}` requests validate the `List-Unsubscribe=One-Click` body and HMAC signature, add the address to `email_suppressions`, and record analytics, campaign, and audit events.
</details>

---

## The BOB Series Ecosystem

**BOB Mailer** is part of the **Break Ordinary Boundaries (BOB)** open-source production AI engineering series by [**Divyanshu Singh Chouhan (@div197)**](https://github.com/div197) at [**AI Engineering School — ABCsteps.com**](https://abcsteps.com/):

| Product | Domain | Highlights |
|---|---|---|
| **[BOB-Mailer](https://github.com/div197/BOB-Mailer)** | Transactional Email | Single-container SQLite WAL runtime, immutable artifacts, signed webhooks, RFC 8058, OpenAPI 3.1 & MCP |
| **[BOB-WhatsApp-MCP](https://github.com/div197/BOB-WhatsApp-MCP)** | Local WhatsApp MCP | Local-first Go + Python WhatsApp bridge with safe approved drafts, FTS5 search & 127 MCP tools |
| **[BOB-Youtube](https://github.com/div197/BOB-Youtube)** | Media & RAG Ingestion | Docker-first `yt-dlp` runtime with OpenAPI service, `/data` corpus contract & transcript pipelines |
| **[BOB-Gemini-Free](https://github.com/div197/BOB-Gemini-Free)** | Local AI Gateway | High-performance Go 3-in-1 OpenAI, Anthropic & Gemini compatible local gateway |
| **[BOB-Astro](https://github.com/div197/BOB-Astro)** | Static Edge Web | Agent-native Astro 7 + Tailwind 4 pure-static Cloudflare Pages substrate |
| **[BOB-Instagram-Downloader](https://github.com/div197/BOB-Instagram-Downloader)** | Media Utilities | Clean Python CLI & workflow utility for Instagram media |
| **[BOB-Lattice-Audit](https://github.com/div197/BOB-Lattice-Audit)** | Formal Verification | Independent mathematical audit and Lean 4 formal certificates |

---

## Created at AI Engineering School — ABCsteps.com

**BOB Mailer** (`div197/BOB-Mailer`) is engineered and maintained by **Divyanshu Singh Chouhan** ([@div197](https://github.com/div197)), Founder of [**AI Engineering School — ABCsteps.com**](https://abcsteps.com/) (`ABC Steps Technologies Pvt Ltd`, Jodhpur, Rajasthan, India).

---

## Legal & License

Independent open-source software built for production engineering and education at [**AI Engineering School — ABCsteps.com**](https://abcsteps.com/). Not affiliated with, endorsed by, or sponsored by Zoho Corporation (ZeptoMail), Google LLC, Docker Inc., or Anthropic PBC. Trademarks belong to their respective owners and are used strictly nominatively. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Licensed under the [MIT License](LICENSE) • Security policy in [SECURITY.md](SECURITY.md) • Citation metadata in [CITATION.cff](CITATION.cff).

*Dedicated to Surendra Singh Chouhan in the spirit of **Niṣkāma Karma Yoga** — fearless, truth-grounded digital craftsmanship.*
