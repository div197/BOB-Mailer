# BOB Mailer v3.0.0 — Quick Start

This quick start verifies the local system. It does not send a real email
until you deliberately configure provider credentials and an approved test
recipient.

## 1. Install

```bash
git clone https://github.com/MirchiBada/BOB-Mailer.git
cd BOB-Mailer
uv sync --extra dev
```

The project targets Python 3.14 (`>=3.14,<3.15`).

## 2. Verify without credentials

```bash
uv run pytest -q
uv run ruff check src tests
uv run python -m compileall -q src tests
uv run bob-mailer --help
```

## 3. Configure locally

```bash
cp .env.example .env
```

Set canonical values in the untracked `.env` file:

```dotenv
EMAIL_PROVIDER=zeptomail
ZEPTOMAIL_API_KEY=your_send_mail_token_here
ZEPTOMAIL_FROM_EMAIL=sender@yourdomain.com
ZEPTOMAIL_FROM_NAME=BOB Mailer
API_AUTH_REQUIRED=true
API_AUTH_TOKEN=replace-with-a-long-random-token
```

The historical `ZEPOMAIL_*` spelling is accepted as a migration alias. New
deployments should use `ZEPTOMAIL_*`. Never commit `.env` or paste the token
into chat.

## 4. Inspect readiness

```bash
uv run bob-mailer config
uv run bob-mailer health --detailed
```

Health can confirm local configuration and endpoint resolution. It does not
claim that a provider send succeeded.

## 5. Exercise the local queue

```bash
uv run bob-mailer enqueue \
  --to user@example.com \
  --subject "Local queue test" \
  --html "<p>Queued locally.</p>"
uv run bob-mailer stats
```

Start the worker only after the provider gate is approved:

```bash
uv run bob-mailer worker
```

## 6. Start the API safely

```bash
uv run bob-mailer api --host 127.0.0.1 --port 8080
```

Public probes:

```bash
curl http://127.0.0.1:8080/api/health/live
curl http://127.0.0.1:8080/api/version
```

Operational routes require the configured token:

```bash
curl -H "Authorization: Bearer $API_AUTH_TOKEN" \
  http://127.0.0.1:8080/api/queue/stats
```

## 7. Controlled live-send gate

Before running `send` or allowing a worker to submit, confirm the sender
address/domain, regional endpoint, recipient, provider quota, and rollback
owner. Use only the approved test address, record the provider response ID,
and keep the credential out of output. A successful local test is not live
delivery proof.

## Troubleshooting

- **Provider not configured**: set `ZEPTOMAIL_API_KEY` in the untracked `.env`.
- **API authentication is not configured**: set a non-empty `API_AUTH_TOKEN` or
  intentionally disable auth only for an isolated local test.
- **401 from the provider**: verify the token and sender setup in ZeptoMail;
  do not print the token while diagnosing.
- **Webhook rejected**: preserve the exact raw body, use the provider secret,
  and verify the `producer-signature` timestamp is inside the configured TTL.
- **Module not found**: run `uv sync --extra dev` from the repository root.

See [CAPABILITIES.md](CAPABILITIES.md) for the proof boundary and
[V3-ARCHITECTURE-RESEARCH.md](V3-ARCHITECTURE-RESEARCH.md) for design and
competition context.
