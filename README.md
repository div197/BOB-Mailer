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
- Provider-neutral `EmailProvider` contract and registry; ZeptoMail is the
  currently implemented adapter.
- Input validation and sanitization at send, queue, campaign, template, and
  webhook boundaries.
- Authenticated operational API with request IDs, body limits, loopback
  default binding, CORS allowlisting, and public liveness/version probes.
- ZeptoMail `producer-signature` verification with timestamp freshness,
  HMAC-SHA256, replay receipt deduplication, and nested payload normalization.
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
uv run bob-mailer worker
uv run bob-mailer api --host 127.0.0.1 --port 8080
uv run bob-mailer scheduler
uv run bob-mailer campaign list
```

The API exposes `/api/health/live`, `/api/health/ready`, `/api/version`,
authenticated send/queue/analytics/campaign routes, and signed webhook
ingress at `/api/webhooks/zeptomail`.

For webhook setup, local verification, and the exact boundary between send
acceptance, Gmail receipt, and provider delivery events, see the
[webhook operations runbook](docs/WEBHOOK-OPERATIONS.md).

## Repository map

```text
src/
  api.py         authenticated HTTP boundary and JSON contracts
  campaigns.py   campaign lifecycle, variants, recipient state
  config.py      environment-backed settings and migration aliases
  database.py    SQLite schema, repositories, leases, rate limits
  providers.py   provider protocol, registry, lazy adapter resolution
  queue.py       validation-aware durable queue
  sanitize.py    boundary sanitization
  sender.py      ZeptoMail adapter
  template_artifacts.py immutable compiled-template contract and provenance
  templates.py   strict, traversal-safe template rendering
  webhooks.py    signed provider events and receipt idempotency
  worker.py      leased queue worker and suppression checks
tests/
  test_mailer.py         compatibility smoke suite
  test_v3_contracts.py   v3 invariant and security regression suite
docs/
  V3-ARCHITECTURE-RESEARCH.md  research, competition, and upgrade boundary
  CASE-STUDY-EMPLOYMENT-VERIFICATION.md  redacted real-world workflow validation
  WEBHOOK-OPERATIONS.md         webhook setup, security, tests, and live gate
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
