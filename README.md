# BOB Mailer v3.0.0 — Stithaprajna

**BOB = Break Ordinary Boundaries.**

BOB Mailer is a local-first, agent-first email delivery system. It separates
request acceptance, durable queueing, provider submission, delivery events,
campaign state, and operational evidence. The default adapter is ZeptoMail;
the application resolves providers through a small registry so delivery
integrations do not leak into queue or campaign code.

This repository is the v3.0.0 August 2026 line. The code and tests prove local
contracts. A successful live send, verified sender domain, DNS, provider
limits, webhook reachability, and production deployment remain operational
gates until explicitly tested with configured credentials.

## What v3 establishes

- Python 3.14 runtime target with an exact `uv.lock` resolution.
- SQLite persistence with WAL, foreign keys, migrations, atomic worker claims,
  leases, stale-job recovery, retries, and bounded queue capacity.
- Aware UTC timestamps with legacy-naive timestamp migration handling.
- Provider-neutral `EmailProvider` contract and registry shipping both
  ZeptoMail (`zeptomail`) and zero-dependency stdlib SMTP (`smtp`, with an
  offline Mailpit dev Compose profile).
- Caller `Idempotency-Key` deduplication (`409` on payload conflict), per-job
  `email_events` timeline, dead-letter inspection/replay (`dlq`), and hot
  SQLite backups (`backup`).
- `HTMLParser`-based sanitization at send, queue, campaign, template, and
  preview boundaries.
- Authenticated operational API with request IDs, body limits, socket timeouts,
  loopback default binding, CORS allowlisting, OpenAPI 3.1 (`/api/openapi.json`),
  Prometheus metrics, and colocated SQLite audit logging.
- ZeptoMail `producer-signature` verification with timestamp freshness,
  HMAC-SHA256, replay receipt deduplication, and a durable SQLite
  `webhook_outbox` with scheduled retries and dead-letter visibility.
- Campaign persistence, variant serialization, monotonic recipient states,
  cancellation boundaries, and sample-size-aware A/B confidence calculation.
- Immutable Template Artifact v1 provenance with deterministic content hashes,
  declared personalization variables, compiled-content safety checks, and
  migration-safe queue references that cannot be rewritten after enqueue.
- Regression coverage for the above invariants plus the legacy compatibility
  smoke suite.

## First principles

The delivery lifecycle is explicit:

```text
accepted → pending/scheduled → processing(leased) → submitted
        → delivered/opened/clicked/bounced/complained
        ↘ failed/cancelled
```

The durable queue gives at-least-once local processing. A lease prevents two
workers from claiming the same pending job at once; it does not make an
external provider request magically exactly-once. Use a stable
`client_reference` and provider-supported idempotency when an adapter offers
it. ZeptoMail submission and webhook receipt are therefore recorded as
separate facts.

## Install and verify

The reproducible path uses [uv](https://github.com/astral-sh/uv):

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests
```

The package also exposes a CLI entry point after installation:

```bash
uv run bob-mailer --help
```

`pip install -r requirements.txt` remains available for environments that do
not use uv, but the lockfile is the release reproducibility boundary.

This repository intentionally has no GitHub Actions workflows. Run the local
`uv` verification commands above before committing or publishing changes.

## Configuration

Copy the example file and keep the real file untracked:

```bash
cp .env.example .env
```

Canonical provider variables are:

```dotenv
EMAIL_PROVIDER=zeptomail
ZEPTOMAIL_API_KEY=your_send_mail_token
ZEPTOMAIL_FROM_EMAIL=sender@yourdomain.com
ZEPTOMAIL_FROM_NAME=BOB Mailer
ZEPTOMAIL_API_URL=https://api.zeptomail.in/v1.1/email
```

`ZEPOMAIL_*` (the historical misspelling) is accepted as a migration alias,
but new deployments should use `ZEPTOMAIL_*`. Do not paste tokens into source,
tests, logs, commits, or chat. The API defaults to loopback and requires an
API token for operational routes:

```dotenv
API_AUTH_REQUIRED=true
API_AUTH_TOKEN=replace-with-a-long-random-token
API_HOST=127.0.0.1
API_PORT=8080
```

The webhook server requires a provider signature by default. Configure the
webhook authentication secret only in the local secret store/environment.

## Use the system

```python
from src import enqueue, get_provider, send

# Immediate provider submission; requires configured credentials.
result = send(
    to="user@example.com",
    subject="Hello from BOB",
    html="<p>Your message is ready.</p>",
)

# Durable local queue; a worker submits it later.
job = enqueue(
    to="user@example.com",
    subject="Queued message",
    html="<p>Queued safely.</p>",
    client_reference="example-123",
)

# Resolve the configured provider without coupling application code to it.
provider = get_provider()
```

Useful commands:

```bash
uv run bob-mailer config
uv run bob-mailer health --detailed
uv run bob-mailer enqueue --to user@example.com --subject "Hi" --html "<p>Hello</p>"
uv run bob-mailer serve --host 127.0.0.1 --port 8080
uv run bob-mailer dlq list
uv run bob-mailer backup --output /tmp/bob_backup.db
uv run bob-mailer worker
uv run bob-mailer api --host 127.0.0.1 --port 8080
uv run bob-mailer scheduler
uv run bob-mailer campaign list
```

### One-command runtime & container deployment

`bob-mailer serve` runs the API, durable queue worker, and autonomous scheduler
together under one `SIGINT`/`SIGTERM`-handled process. Before binding a
non-loopback address or running with `APP_ENV=production`, it fails fast if
`API_AUTH_TOKEN` (or `WEBHOOK_SECRET` when webhooks are enabled) is missing or
still set to an example placeholder.

With real secrets configured in `.env`, a single-host persistent deployment can
start with one command:

```bash
docker compose up -d --build
```

For 100% offline local development with visual inbox inspection via Mailpit
(`http://127.0.0.1:8025`), run:

```bash
docker compose -f docker-compose.dev.yml up -d --build
```

The production container persists SQLite state in the `bob_mailer_data` volume
and binds loopback `127.0.0.1:8090` by default (`BOB_HOST_PORT` overrideable)
for placement behind a TLS reverse proxy or tunnel (such as Caddy, nginx, or
`cloudflared`).

The API exposes `/api/health/live`, `/api/health/ready`, `/api/version`,
authenticated send/queue/analytics/campaign routes, and signed webhook
ingress at `/api/webhooks/zeptomail`.

For webhook setup, local verification, and the exact boundary between send
acceptance, Gmail receipt, and provider delivery events, see the
[webhook operations runbook](docs/WEBHOOK-OPERATIONS.md).

## Repository map

```text
src/
  api.py                authenticated HTTP boundary, JSON contracts, OpenAPI 3.1
  audit.py              colocated WAL SQLite audit trail
  campaigns.py          campaign lifecycle, variants, recipient state
  config.py             environment-backed settings and migration aliases
  database.py           SQLite schema, leases, idempotency_keys, webhook_outbox, backup
  mcp_server.py         zero-dependency JSON-RPC 2.0 MCP stdio server for AI agents
  providers.py          provider protocol, registry, lazy adapter resolution
  providers_smtp.py     zero-dependency stdlib SMTP adapter (Mailpit / SMTP relays)
  queue.py              validated/idempotent durable queue, timeline events, DLQ replay
  sanitize.py           HTML-parser & boundary sanitization
  sender.py             ZeptoMail HTTP adapter
  supervisor.py         unified API + Worker + Scheduler supervisor & deploy guardrails
  template_artifacts.py immutable compiled-template contract and provenance
  templates.py          strict, traversal-safe template rendering
  unsubscribe.py        RFC 8058 HMAC-signed one-click unsubscribe tokens & headers
  webhooks.py           signed provider events, receipt ledger, durable webhook outbox
  worker.py             leased queue worker, suppression filter, metrics & audit
tests/
  test_mailer.py        compatibility smoke suite
  test_v3_contracts.py  v3/v3.1 invariant, reliability, and security regression suite
docs/
  API-REFERENCE.md                      current v3 HTTP API contract
  ARCHITECTURE-DECISIONS.md             ADRs vs open-source GitHub peers
  CAPABILITIES.md                       local vs live operational evidence ledger
  CASE-STUDY-EMPLOYMENT-VERIFICATION.md redacted real-world workflow validation
  CLI-REFERENCE.md                      CLI command reference
  DEPLOYMENT-OPERATIONS.md              OrbStack/Docker, TLS proxy, backups, rollback
  PROVIDER-ADAPTER-GUIDE.md             EmailProvider contributor contract
  QUICKSTART.md                         local, offline Mailpit, and Docker quick start
  SECURITY-THREAT-MODEL.md              STRIDE threat model and residual risks
  V3-ARCHITECTURE-RESEARCH.md           research, competition, and upgrade boundary
  WEBHOOK-OPERATIONS.md                 signed webhook setup, outbox, and live gate
```

## Scope and competition

The v3 research compares BOB Mailer with provider APIs and adjacent systems:
ZeptoMail, Resend, Postmark, Amazon SES, Mailgun, listmonk, Novu, Mautic,
Hyvor Relay, Celery, and Temporal. The resulting decision is deliberately
small: adopt the provider contract, stable references, signed webhooks, and
reproducible Python tooling; do not import a broker, workflow engine, or
marketing suite until a measured workload requires it.

The names “Invoke 0” and “Email 0” were not treated as precise competitors:
they can refer to unrelated products. The exact repository or URL is required
before making a product comparison.

See [the v3 research record](docs/V3-ARCHITECTURE-RESEARCH.md) for source
links, trade-offs, and the explicit operational gates.

## License

MIT. See [LICENSE](LICENSE).

**जय श्रीकृष्ण!**
