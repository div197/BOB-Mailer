# CLAUDE.md - BOB Mailer v2.2.0 Ultimate Stable

**BOB = Break Ordinary Boundaries**

> Enterprise-Grade Autonomous Email System
> Dedicated to: Surendra Singh Chouhan
> Philosophy: Nishkaam Karma Yoga (Selfless Service)

---

## What BOB Mailer Actually Does

BOB Mailer is a **production-ready email system** that sends transactional emails via ZeptoMail (India region). It provides:

### Fully Working Features

| Feature | Status | Description |
|---------|--------|-------------|
| Direct Email Sending | **Working** | Send emails immediately via ZeptoMail API |
| Queue-based Processing | **Working** | SQLite-backed job queue with priorities |
| Background Worker | **Working** | Daemon that processes queued emails |
| Automatic Retries | **Working** | Exponential backoff (3 retries, configurable) |
| Rate Limiting | **Working** | Token bucket algorithm prevents API throttling |
| Batch Sending | **Working** | Send multiple emails with personalization |
| Template Support | **Working** | Markdown/HTML templates with Jinja2 |
| Email Validation | **Working** | RFC 5322 compliant with typo detection |
| Input Sanitization | **Working** | Security at all entry points |
| Analytics Tracking | **Working** | Track sent, delivered, opened, clicked, bounced |
| REST API Server | **Working** | No external dependencies (built-in http.server) |
| CLI Interface | **Working** | 16 colorful commands |
| Webhook Handler | **Working** | Process ZeptoMail delivery events |
| Health Monitoring | **Working** | System health checks |
| Audit Logging | **Working** | Comprehensive operation trail |
| Autonomous Scheduler | **Working** | Background tasks for cleanup & monitoring |

### Partially Working Features

| Feature | Status | Notes |
|---------|--------|-------|
| Campaign Management | **Partial** | CRUD works, A/B execution needs testing |
| Campaign Auto-start | **Partial** | Scheduler task exists, integration untested |

---

## Technical Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                 BOB MAILER v2.2.0 ULTIMATE                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  INTERFACE LAYER                                                 │
│  ┌─────────┐  ┌─────────┐  ┌──────────┐  ┌──────────┐          │
│  │   CLI   │  │   API   │  │ WEBHOOKS │  │SCHEDULER │          │
│  │(16 cmds)│  │(16 eps) │  │ (events) │  │(6 tasks) │          │
│  └────┬────┘  └────┬────┘  └────┬─────┘  └────┬─────┘          │
│       └────────────┴────────────┴─────────────┘                  │
│                           │                                      │
│  CORE LAYER               ▼                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │
│  │  QUEUE   │  │  SENDER  │  │  WORKER  │  │ CAMPAIGNS│        │
│  │(priority)│  │ (retry)  │  │(graceful)│  │  (A/B)   │        │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘        │
│       └─────────────┴─────────────┴─────────────┘                │
│                           │                                      │
│  DATA LAYER               ▼                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │
│  │ DATABASE │  │TEMPLATES │  │VALIDATORS│  │  AUDIT   │        │
│  │ (SQLite) │  │(Markdown)│  │ (RFC5322)│  │ (trail)  │        │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘        │
│                           │                                      │
│                           ▼                                      │
│                   ┌──────────────┐                               │
│                   │  ZEPTOMAIL   │                               │
│                   │ API (India)  │                               │
│                   │ .zeptomail.in│                               │
│                   └──────────────┘                               │
└─────────────────────────────────────────────────────────────────┘
```

---

## Codebase Structure

```
BOB-Mailer/
├── src/                      # Source code (~10,000 lines, 19 modules)
│   ├── __init__.py           # Package exports + quick functions
│   ├── config.py             # Pydantic configuration
│   ├── database.py           # SQLite + repositories
│   ├── queue.py              # Email queue system
│   ├── sender.py             # ZeptoMailer client
│   ├── worker.py             # Background worker daemon
│   ├── templates.py          # Template manager
│   ├── cli.py                # CLI (16 commands)
│   ├── api.py                # REST API (16 endpoints)
│   ├── exceptions.py         # Exception hierarchy (20+ types)
│   ├── validators.py         # Email validation (RFC 5322)
│   ├── sanitize.py           # Input sanitization
│   ├── analytics.py          # Metrics tracking
│   ├── health.py             # Health monitoring
│   ├── preview.py            # Email preview/rendering
│   ├── campaigns.py          # Campaign management
│   ├── webhooks.py           # Webhook handler
│   ├── scheduler.py          # Autonomous scheduler
│   └── audit.py              # Audit logging
├── tests/
│   └── test_mailer.py        # 17 tests (all passing)
├── docs/                     # Documentation
├── templates/                # Email templates (auto-created)
├── archive/                  # Outdated docs
├── requirements.txt          # Dependencies
├── .env.example              # Environment template
├── CLAUDE.md                 # This file
└── README.md                 # Project README
```

---

## Quick Reference

### Send Email Immediately
```python
from src import send
result = send(
    to="user@example.com",
    subject="Hello",
    html="<h1>Welcome!</h1>"
)
print(f"Success: {result['success']}, ID: {result.get('request_id')}")
```

### Queue Email for Background Processing
```python
from src import enqueue, start_worker

# Queue the email
job = enqueue(
    to="user@example.com",
    subject="Hello",
    html="<h1>Welcome!</h1>",
    priority=3  # HIGH (1=CRITICAL, 5=NORMAL, 9=BULK)
)

# Start worker (in separate process/terminal)
start_worker()
```

### CLI Commands
```bash
# Send immediately
python -m src.cli send --to user@example.com --subject "Hi" --html "<p>Hello</p>"

# Queue for worker
python -m src.cli enqueue --to user@example.com --subject "Hi" --priority high

# Start background worker
python -m src.cli worker

# Start REST API server
python -m src.cli api --port 8080

# Start autonomous scheduler
python -m src.cli scheduler

# Show system health
python -m src.cli health --detailed

# Show statistics
python -m src.cli stats

# Show analytics
python -m src.cli analytics

# View audit log
python -m src.cli audit --stats

# Send test email
python -m src.cli test --to your@email.com

# Show configuration
python -m src.cli config

# Show version
python -m src.cli version
```

### REST API Endpoints
```
GET  /api/health              - Health check
GET  /api/version             - Version info
POST /api/send                - Send email
POST /api/send/batch          - Send batch
POST /api/queue/enqueue       - Queue email
GET  /api/queue/stats         - Queue stats
GET  /api/queue/jobs          - List jobs
GET  /api/queue/jobs/:id      - Get job
DELETE /api/queue/jobs/:id    - Cancel job
GET  /api/analytics           - Analytics
GET  /api/campaigns           - List campaigns
POST /api/campaigns           - Create campaign
GET  /api/campaigns/:id       - Get campaign
POST /api/campaigns/:id/start - Start campaign
POST /api/webhooks/zeptomail  - Handle webhook
GET  /api/metrics             - Prometheus metrics
```

---

## Configuration

### Required Environment Variables
```bash
ZEPOMAIL_API_KEY=your_zeptomail_send_mail_token  # REQUIRED
```

### Optional Environment Variables
```bash
# Sender
ZEPOMAIL_FROM_EMAIL=sender@yourdomain.com
ZEPOMAIL_FROM_NAME=Your App Name
ZEPOMAIL_API_URL=https://api.zeptomail.in/v1.1/email  # India region

# Tracking
ENABLE_CLICK_TRACKING=True
ENABLE_OPEN_TRACKING=True

# Rate Limiting
RATE_LIMIT_PER_SECOND=10
RATE_LIMIT_PER_MINUTE=100
RATE_LIMIT_PER_HOUR=1000

# Retries
MAX_RETRIES=3
RETRY_DELAY=1.0
RETRY_BACKOFF=2.0
```

---

## Email Job Flow

```
┌─────────┐     ┌──────────┐     ┌────────────┐     ┌───────────┐
│ PENDING │────▶│PROCESSING│────▶│ COMPLETED  │     │           │
└─────────┘     └──────────┘     └────────────┘     │  FAILED   │
     │               │                               │(max retry)│
     │               │                               └───────────┘
     │               ▼                                     ▲
     │          ┌─────────┐                               │
     │          │ FAILED  │───(retry with backoff)───────┘
     │          │(retry<3)│
     │          └─────────┘
     │               │
     │               ▼
     │          ┌───────────┐
     └─────────▶│ SCHEDULED │ (if scheduled_at set)
                └───────────┘
```

---

## Priority Levels

| Level | Value | Use Case |
|-------|-------|----------|
| CRITICAL | 1 | Password resets, 2FA codes |
| HIGH | 3 | Order confirmations, alerts |
| NORMAL | 5 | Welcome emails, notifications |
| LOW | 7 | Weekly digests, reports |
| BULK | 9 | Newsletters, marketing |

---

## Scheduler Tasks (Autonomous)

| Task | Interval | Purpose |
|------|----------|---------|
| campaign_scheduler | 60s | Auto-start scheduled campaigns |
| campaign_completion | 5m | Detect and mark completed campaigns |
| job_cleanup | 1h | Delete old completed jobs |
| bounce_processor | 5m | Add bounced emails to suppression |
| health_monitor | 60s | Periodic health checks |
| stale_job_recovery | 2m | Reset stuck processing jobs |

---

## Database Tables

| Table | Purpose |
|-------|---------|
| email_jobs | Queue of email jobs |
| email_events | Delivery events (sent, opened, etc.) |
| statistics | Aggregated stats |
| rate_limits | Rate limiter state |
| campaigns | Campaign definitions |
| campaign_recipients | Per-recipient tracking |
| campaign_variants | A/B test variants |
| audit_log | Audit trail |
| analytics_events | Analytics data |

---

## Testing

```bash
# Run all 17 tests
python tests/test_mailer.py

# Send live test email
python -m src.cli test --to your@email.com
```

---

## Important Notes

1. **ZeptoMail India Region**: API endpoint is `api.zeptomail.in` (not .com)
2. **SQLite Only**: No Redis required - everything uses SQLite with WAL mode
3. **Thread-Safe**: Database connections are thread-local
4. **Graceful Shutdown**: Worker handles SIGINT/SIGTERM properly
5. **psutil Optional**: Install for detailed system metrics in health checks
6. **Test Email Default**: `recipient@example.com` (in sender.py)

---

## Version Info

- **Version**: 2.2.0 Ultimate Stable
- **Codename**: Autonomous
- **Lines of Code**: ~10,000
- **Modules**: 19
- **CLI Commands**: 16
- **API Endpoints**: 16
- **Tests**: 17 (100% passing)
- **Last Updated**: 26 January 2026

---

**जय श्रीकृष्ण!**
