# BOB Mailer v3 — Quick Start

This quick start covers local verification, offline Mailpit development, and one-command Docker/OrbStack deployment without sending a real email until you explicitly configure live credentials and an approved recipient.

## 1. Install & Verify Locally

```bash
git clone https://github.com/MirchiBada/BOB-Mailer.git
cd BOB-Mailer
uv sync --extra dev
uv run --frozen --extra dev pytest -q
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv run --frozen --extra dev pip-audit -r requirements.txt
```

The project targets Python 3.14 (`>=3.14,<3.15`).

## 2. Offline End-to-End Dev Stack (Mailpit — Zero API Keys)

Test the entire API -> SQLite queue -> Worker -> SMTP -> rendered inbox flow locally:

```bash
docker compose -f docker-compose.dev.yml up -d --build
```

- **BOB Mailer Dev API**: `http://127.0.0.1:8091`
- **Mailpit Web Inbox UI**: `http://127.0.0.1:8025`

Enqueue a test email with `Idempotency-Key`:

```bash
curl -s -X POST http://127.0.0.1:8091/api/queue/enqueue \
  -H "Authorization: Bearer bob-local-dev-token-0123456789abcdef" \
  -H "Idempotency-Key: dev-smoke-001" \
  -H "Content-Type: application/json" \
  -d '{"to":["dev@example.com"],"subject":"Mailpit Smoke","html":"<p>Works offline!</p>"}'
```

## 3. Configure Live Credentials Safely

```bash
cp .env.example .env
chmod 600 .env
```

Set real values in untracked `.env` (never commit `.env` or paste tokens in chat):

```dotenv
EMAIL_PROVIDER=zeptomail
ZEPTOMAIL_API_KEY=your_send_mail_token_here
ZEPTOMAIL_FROM_EMAIL=sender@yourdomain.com
ZEPTOMAIL_FROM_NAME=BOB Mailer
API_AUTH_REQUIRED=True
API_AUTH_TOKEN=<48-char-random-secret>
WEBHOOK_SECRET=<48-char-random-secret>
```

Inspect configuration and readiness without printing secrets:

```bash
uv run bob-mailer config
uv run bob-mailer health --detailed
```

## 4. Run Unified One-Command Runtime

### Native Local Process
```bash
uv run bob-mailer serve --host 127.0.0.1 --port 8080
```

### Production Container (OrbStack / Docker Compose)
```bash
docker compose up -d --build
docker compose ps
```

By default, `docker-compose.yml` binds `127.0.0.1:8090 -> container:8080` (configurable via `BOB_HOST_PORT`), persists SQLite WAL data in volume `bob_mailer_data`, and runs as non-root `uid=10001`.

Public probes & OpenAPI schema:
```bash
curl -s http://127.0.0.1:8090/api/health/live
curl -s http://127.0.0.1:8090/api/health/ready
curl -s http://127.0.0.1:8090/api/openapi.json
```

Authenticated operational calls:
```bash
curl -s -H "Authorization: Bearer $API_AUTH_TOKEN" \
  http://127.0.0.1:8090/api/queue/stats
```

## 5. Inspect Jobs, DLQ, Audit Trail & Backups

```bash
docker compose exec bob-mailer bob-mailer stats
docker compose exec bob-mailer bob-mailer status <JOB_ID>
docker compose exec bob-mailer bob-mailer dlq list
docker compose exec bob-mailer bob-mailer audit --stats
docker compose exec bob-mailer bob-mailer backup --output /data/backups/bob.db
```

See [API-REFERENCE.md](API-REFERENCE.md), [DEPLOYMENT-OPERATIONS.md](DEPLOYMENT-OPERATIONS.md), and [WEBHOOK-OPERATIONS.md](WEBHOOK-OPERATIONS.md) for full details.
