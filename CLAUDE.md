# BOB Mailer v3.0.0 — Agent Operating Guide

BOB means **Break Ordinary Boundaries**. This file is the repository-local
guide for agents working on the August 2026 v3 line.

## Truth boundary

The live source tree, tests, configuration schema, and provider documentation
are authoritative. Keep these claims separate:

- **Proven locally**: code-path behavior covered by `pytest`, Ruff, compile
  checks, and isolated fake-transport tests.
- **Operationally pending**: live ZeptoMail authentication, sender/domain
  verification, DNS, provider quotas, public webhook delivery, and deployment
  supervision.
- **Never claim**: a real email was delivered unless a controlled live test
  produced provider evidence.

Never request or paste credentials into source control, chat, test output,
logs, memory, or commit messages. Use an untracked `.env` or an approved
secret store. Any live send needs a separate explicit operational gate.

## Runtime and verification

The release target is Python `>=3.14,<3.15`; the checked local runtime is
Python 3.14.6. Use the lockfile and the project toolchain:

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests
uv run python -m compileall -q src tests
uv run pip-audit -r requirements.txt
```

Do not use Python 3.15 prerelease behavior as a release proof. Do not treat a
provider endpoint DNS check as a successful send.

GitHub Actions are intentionally not used in this repository. Do not create or
reintroduce `.github/workflows` unless the user explicitly reverses this
decision. Release evidence comes from the local `uv` gate suite and an
itemized manual review of the diff and secret surfaces.

## Architecture

```text
CLI / API / webhook ingress
            ↓
validation + sanitization + request identity
            ↓
SQLite repositories (WAL, FK, migrations, leases, receipt ledger)
            ↓
queue / campaign state machines / worker
            ↓
EmailProvider registry → ZeptoMail adapter today
            ↓
provider result + signed delivery webhooks + analytics evidence
```

The queue is at-least-once locally. Atomic claims and leases prevent concurrent
workers from claiming one pending row, but cannot make an external POST
exactly-once. Keep `client_reference` stable and add provider idempotency only
through the adapter contract when supported.

## Important modules

| Module | Boundary |
|---|---|
| `src/config.py` | Pydantic settings, secure field repr, v3 defaults, legacy env aliases |
| `src/providers.py` | `EmailProvider` protocol, registry, lazy provider factory |
| `src/sender.py` | ZeptoMail HTTP adapter and provider payload contract |
| `src/database.py` | SQLite schema, migrations, job leases, rate limits |
| `src/queue.py` | validated enqueue, atomic dequeue, retry/cancel lifecycle |
| `src/worker.py` | suppression check, provider submission, result accounting |
| `src/webhooks.py` | ZeptoMail producer signature, payload normalization, dedup ledger |
| `src/campaigns.py` | campaign/variant persistence and recipient state transitions |
| `src/api.py` | authenticated agent-first JSON API, request/body/CORS controls |
| `src/templates.py` | strict Jinja rendering, safe template paths, sanitized HTML |
| `src/template_artifacts.py` | immutable compiled-template contract, hashes, and variable declarations |
| `src/time_utils.py` | aware UTC serialization and legacy timestamp parsing |

Webhook setup and evidence boundaries are maintained in
`docs/WEBHOOK-OPERATIONS.md`. A send-API success, mailbox receipt, and
provider delivery/open/click webhook are separate facts.

## Provider configuration

Use canonical names in new deployments:

```dotenv
EMAIL_PROVIDER=zeptomail
ZEPTOMAIL_API_KEY=...
ZEPTOMAIL_FROM_EMAIL=...
ZEPTOMAIL_FROM_NAME=BOB Mailer
ZEPTOMAIL_API_URL=https://api.zeptomail.in/v1.1/email
```

`ZEPOMAIL_*` is accepted only as a migration alias for the historical typo.
The adapter must send the provider’s required `Authorization:
zoho-enczapikey <token>` contract. Do not silently invent a second provider
implementation inside queue, campaign, or API code; register an adapter in
`src/providers.py`.

## API and webhook security

- API binds to `127.0.0.1` by default.
- `/api/health/live`, `/api/health/ready`, and `/api/version` are public; other
  operational routes require a Bearer token or `X-API-Key` when auth is on.
- Request IDs are returned as `X-Request-ID`; errors are safe JSON and do not
  expose provider tokens or tracebacks.
- Body size and CORS origins are configured, not wildcarded by default.
- ZeptoMail webhook signatures are required by default, timestamp-bounded, and
  receipt-deduplicated. The raw body used for signature verification must be
  preserved.

## Change discipline

1. Read the current implementation and tests before editing.
2. Preserve migration compatibility for existing SQLite rows and old env names.
3. Add a focused regression test for each state, security, or provider-shape
   invariant changed.
4. For template sends, preserve the exact artifact ID, revision, and content
   hash on the queued job; never resolve a mutable template name at delivery
   time.
5. Run the complete local checks before claiming completion.
6. Inspect `git diff` for secrets, accidental generated files, and version
   drift. Keep `.env`, databases, `.venv`, and logs untracked.

Avoid introducing Celery, Temporal, Redis, a web framework, or a frontend only
because they are fashionable. The v3 research record explains when each could
be justified by a measured workload.

## Current release boundary

This is v3.0.0, codename **Stithaprajna**. It is a verified local engineering
baseline, not proof of live production delivery. See
`docs/V3-ARCHITECTURE-RESEARCH.md` and `README.md` for the full research and
operational gate ledger.
