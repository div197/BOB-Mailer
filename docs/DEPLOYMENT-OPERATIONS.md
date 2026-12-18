# BOB Mailer v3 — Deployment & Operations Runbook

Status: verified against OrbStack Docker & Python 3.14 (`uv.lock`)

BOB Mailer is designed for **single-host, persistent-volume deployment** with zero external broker infrastructure. One container runs the API, durable queue worker, and autonomous scheduler together via `bob-mailer serve`.

---

## 1. Deployment Topology

```text
Internet / ZeptoMail Webhooks
            │ HTTPS (TLS termination)
            ▼
  Caddy / nginx / cloudflared
            │ HTTP (raw body + producer-signature preserved)
            ▼
  127.0.0.1:8090 -> container :8080
  ┌──────────────────────────────────────────────┐
  │ bob-mailer serve (non-root uid=10001)        │
  │  ├── API Server (ThreadingHTTPServer)        │
  │  ├── Queue Worker (atomic SQLite leases)     │
  │  └── Scheduler (stale recovery, outbox, DLQ) │
  └──────────────────────┬───────────────────────┘
                         │ persistent volume (/data)
                         ▼
         bob_mailer.db (WAL) + bob_mailer_audit.db (WAL)
```

> [!WARNING]
> Do not deploy multiple horizontally scaled replicas against local SQLite files. Because SQLite is single-host, run one container with an attached persistent volume (OrbStack, Docker host, VPS, or single-volume Fly.io machine).

---

## 2. Pre-Flight Secret Provisioning

Never bake `.env` or `*.db` into container images (`.dockerignore` blocks both). Keep `.env` untracked with `0600` permissions:

```bash
cp .env.example .env
chmod 600 .env
```

Generate strong secrets (48 chars each) without pasting them in shell history or chat:

```bash
python3 -c 'import secrets; print("API_AUTH_TOKEN=" + secrets.token_urlsafe(36))'
python3 -c 'import secrets; print("WEBHOOK_SECRET=" + secrets.token_urlsafe(36))'
```

`bob-mailer serve` **fails fast with exit code `2`** if you run in `APP_ENV=production` or bind a non-loopback host while `API_AUTH_TOKEN` (or `WEBHOOK_SECRET` when `ENABLE_WEBHOOKS=True`) is missing, shorter than 24 characters, or still equal to an example placeholder.

---

## 3. One-Command Production Launch (OrbStack / Docker Compose)

```bash
docker compose up -d --build
```

Verify health, config posture, and volume permissions:

```bash
docker compose ps
docker compose exec bob-mailer bob-mailer config
docker compose exec bob-mailer bob-mailer health --detailed
```

Default port mapping in [docker-compose.yml](../docker-compose.yml):
- Host loopback: `127.0.0.1:8090` -> container `8080` (override with `BOB_HOST_PORT=<port>`)
- OrbStack local DNS: `http://bob-mailer.orb.local:8080`
- Container enforces `APP_ENV=production`, `DEBUG=False`, `USER bob` (`uid=10001`), `restart: unless-stopped`, `stop_grace_period: 15s`, and Docker `HEALTHCHECK` against `/api/health/live`.

---

## 4. Offline Local Development with Mailpit

To test the entire queue -> worker -> SMTP -> rendered inbox flow completely offline without real provider credentials:

```bash
docker compose -f docker-compose.dev.yml up -d --build
```

- **BOB Mailer Dev API**: `http://127.0.0.1:8091` (`Authorization: Bearer bob-local-dev-token-0123456789abcdef`)
- **Mailpit Web Inbox UI**: `http://127.0.0.1:8025`

---

## 5. HTTPS Reverse Proxy / Cloudflare Tunnel for Live Webhooks

To receive signed ZeptoMail webhooks at `/api/webhooks/zeptomail`, terminate TLS in front of `127.0.0.1:8090` without altering raw request bytes or headers:

### Option A — Cloudflare Tunnel (`cloudflared`)
```bash
cloudflared tunnel --url http://127.0.0.1:8090
```
For permanent production use, configure a named Cloudflare Tunnel routing `https://mailer.yourdomain.com` -> `http://127.0.0.1:8090`.

### Option B — Caddy (`Caddyfile`)
```caddyfile
mailer.yourdomain.com {
    reverse_proxy 127.0.0.1:8090
}
```

Then configure `https://mailer.yourdomain.com/api/webhooks/zeptomail` and the matching `WEBHOOK_SECRET` in ZeptoMail's Webhooks panel and set `ENABLE_WEBHOOKS=True`.

---

## 6. Hot Backups, Restore & Continuous Replication

### On-Demand Hot Backup (Zero Downtime)
BOB Mailer uses SQLite's Online Backup API (`sqlite3.Connection.backup()`), which safely snapshots active WAL databases without stopping the worker:

```bash
docker compose exec bob-mailer bob-mailer backup --output /data/backups/bob_$(date -u +%Y%m%dT%H%M%SZ).db
```

Copy backups off-host to encrypted object storage or another volume.

### Continuous Streaming Replication (Optional Litestream)
For zero-RPO VPS deployments, run [Litestream](https://github.com/benbjohnson/litestream) against `/data/bob_mailer.db` streaming WAL frames to S3 or Cloudflare R2 (`litestream replicate`).

### Restore Procedure
1. `docker compose stop bob-mailer`
2. Replace `/data/bob_mailer.db` (and remove stale `-wal`/`-shm` sidecars) from the verified backup file.
3. `docker compose up -d bob-mailer`
4. Verify `docker compose exec bob-mailer bob-mailer health --detailed` and `bob-mailer stats`.

---

## 7. Operational Commands & Rollback

```bash
# Inspect live queue, DLQ, audit log, and container logs
docker compose exec bob-mailer bob-mailer stats
docker compose exec bob-mailer bob-mailer dlq list
docker compose exec bob-mailer bob-mailer dlq replay <JOB_ID>
docker compose exec bob-mailer bob-mailer audit --stats
docker compose logs -f --tail=100 bob-mailer

# Graceful restart (SIGTERM -> clean supervisor teardown)
docker compose restart bob-mailer

# Rollback to a previous git commit
git checkout <known-good-commit>
docker compose up -d --build
```
