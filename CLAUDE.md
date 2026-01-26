# CLAUDE.md - AI Assistant Guide for BOB-Mailer

**BOB = Break Ordinary Boundaries**

This document provides essential context for AI assistants working with the BOB-Mailer codebase.

## Project Overview

**BOB Mailer** is an enterprise-grade autonomous email system v2.0 Ultimate. It provides:
- Queue-based email processing with SQLite backend
- Automatic retries with exponential backoff
- Rate limiting and batch sending
- Template support with Markdown/HTML
- Worker daemon for background processing
- Campaign management with A/B testing
- Analytics and metrics tracking
- Health monitoring with Prometheus metrics
- REST API server
- Webhook handlers for delivery events
- Beautiful CLI interface with colors

### Philosophy
The project follows **Nishkaam Karma Yoga** (Selfless Service) and is dedicated to Surendra Singh Chouhan.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    BOB MAILER v2.0 ULTIMATE ARCHITECTURE                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐               │
│   │   CLI    │   │   API    │   │ WEBHOOKS │   │ CAMPAIGNS│               │
│   │ (cli.py) │   │ (api.py) │   │(webhooks)│   │(campaigns│               │
│   └────┬─────┘   └────┬─────┘   └────┬─────┘   └────┬─────┘               │
│        │              │              │              │                       │
│        └──────────────┴──────────────┴──────────────┘                       │
│                              │                                              │
│                              ▼                                              │
│   ┌──────────────────────────────────────────────────────────────────┐     │
│   │                         CORE LAYER                                │     │
│   │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────┐ │     │
│   │  │  QUEUE   │  │  SENDER  │  │  WORKER  │  │    ANALYTICS     │ │     │
│   │  │(queue.py)│  │(sender.py│  │(worker.py│  │  (analytics.py)  │ │     │
│   │  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────────┬─────────┘ │     │
│   └───────┼─────────────┼─────────────┼─────────────────┼───────────┘     │
│           │             │             │                 │                   │
│           └─────────────┴─────────────┴─────────────────┘                   │
│                              │                                              │
│                              ▼                                              │
│   ┌──────────────────────────────────────────────────────────────────┐     │
│   │                       DATA LAYER                                  │     │
│   │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────┐ │     │
│   │  │ DATABASE │  │TEMPLATES │  │VALIDATORS│  │   EXCEPTIONS     │ │     │
│   │  │ (SQLite) │  │(Markdown)│  │  (RFC)   │  │  (Error Codes)   │ │     │
│   │  └──────────┘  └──────────┘  └──────────┘  └──────────────────┘ │     │
│   └──────────────────────────────────────────────────────────────────┘     │
│                              │                                              │
│                              ▼                                              │
│                     ┌──────────────┐                                        │
│                     │  ZEPTOMAIL   │                                        │
│                     │  API (.in)   │                                        │
│                     └──────────────┘                                        │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Codebase Structure

```
BOB-Mailer/
├── src/                       # Main source code
│   ├── __init__.py            # Package exports (v2.0.0)
│   ├── config.py              # Configuration (Pydantic)
│   ├── database.py            # SQLite database + repositories
│   ├── queue.py               # Email queue system
│   ├── sender.py              # ZeptoMailer with retry logic
│   ├── worker.py              # Background worker daemon
│   ├── templates.py           # Template manager
│   ├── cli.py                 # Beautiful CLI interface
│   ├── api.py                 # REST API server
│   ├── exceptions.py          # Custom exception hierarchy
│   ├── validators.py          # Email & content validation
│   ├── analytics.py           # Metrics tracking system
│   ├── health.py              # Health monitoring & Prometheus
│   ├── preview.py             # Email preview & rendering
│   ├── campaigns.py           # Campaign management & A/B testing
│   └── webhooks.py            # Webhook handler for events
├── tests/
│   └── test_mailer.py         # Test suite (8 tests)
├── docs/                      # Documentation
│   ├── API-REFERENCE.md
│   ├── SETUP-GUIDE.md
│   └── ZEPTOMAIL-API.md
├── templates/                 # Email templates (auto-created)
├── requirements.txt           # Python dependencies
├── .env                       # Configuration (gitignored)
├── .env.example               # Environment template
├── bob_mailer.db              # SQLite database (auto-created)
├── README.md
├── CLAUDE.md                  # This file
└── LICENSE
```

---

## Key Components

### Core Components

#### `src/config.py` - Configuration
- **Pydantic BaseSettings** for type-safe config
- Auto-loads from `.env` file
- Key settings: API credentials, rate limiting, retries, tracking

#### `src/database.py` - SQLite Database
- **Database** class - thread-safe SQLite with WAL mode
- **JobRepository** - CRUD for email jobs
- **RateLimiter** - Token bucket rate limiting
- Tables: `email_jobs`, `email_events`, `statistics`, `rate_limits`

#### `src/queue.py` - Queue System
- **EmailQueue** class - high-level queue API
- Methods: `enqueue()`, `enqueue_batch()`, `dequeue()`, `complete()`, `fail()`
- Priority levels: CRITICAL(1), HIGH(3), NORMAL(5), LOW(7), BULK(9)

#### `src/sender.py` - ZeptoMailer
- **ZeptoMailer** class - email sending with retries
- HTTP session with retry strategy
- Methods: `send()`, `send_batch()`, `send_template()`

#### `src/worker.py` - Background Worker
- **Worker** class - processes queue in background
- Graceful shutdown (SIGINT/SIGTERM)
- Event callbacks for monitoring

### v2.0 Ultimate Components

#### `src/exceptions.py` - Exception Hierarchy
Custom exception classes for precise error handling:
- `BOBMailerError` - Base exception
- `ConfigurationError`, `MissingAPIKeyError`
- `ValidationError`, `InvalidEmailError`, `InvalidContentError`
- `APIError`, `RateLimitError`, `AuthenticationError`
- `QueueError`, `QueueFullError`, `JobNotFoundError`
- `TemplateError`, `DatabaseError`, `WorkerError`

#### `src/validators.py` - Validation System
RFC-compliant validation:
- `validate_email()` - RFC 5322 email validation
- `validate_email_list()` - Batch validation
- `validate_html_content()` - HTML content validation
- `validate_attachment()` - File attachment validation
- Typo detection (gmial.com → gmail.com)
- Disposable email detection

#### `src/analytics.py` - Analytics System
Email metrics tracking:
- Event tracking: sent, delivered, opened, clicked, bounced
- Daily aggregates for fast querying
- Campaign-level metrics
- `EmailMetrics` dataclass with calculated rates

#### `src/health.py` - Health Monitoring
System health checks:
- Database connectivity check
- API availability check
- Queue status check
- Rate limiter status
- Prometheus-compatible metrics export
- Kubernetes liveness/readiness probes

#### `src/preview.py` - Email Preview
Email rendering system:
- CSS inlining for email compatibility
- HTML to plain text conversion
- Mobile responsiveness
- Browser preview generation
- Dark mode support

#### `src/campaigns.py` - Campaign Management
Full campaign system:
- Campaign CRUD operations
- A/B testing with variants
- Subject/content/sender variants
- Statistical significance calculation
- Auto winner selection
- Scheduled sending

#### `src/webhooks.py` - Webhook Handler
Delivery event processing:
- ZeptoMail webhook parsing
- Event types: sent, delivered, opened, clicked, bounced
- Signature verification
- Async processing queue
- Analytics integration

#### `src/api.py` - REST API Server
Lightweight API server:
- No external dependencies (uses http.server)
- Full CRUD operations
- Health endpoints
- Prometheus metrics endpoint
- CORS support

#### `src/cli.py` - Beautiful CLI
Enhanced CLI with colors:
- ANSI color output
- Progress bars and spinners
- Status indicators
- Commands: send, enqueue, worker, stats, analytics, api, test, config

---

## Development Commands

### Setup
```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your ZeptoMail API key
```

### Testing
```bash
# Run test suite (8 tests)
python tests/test_mailer.py

# Test imports
python -c "from src import *; print('OK')"

# Send test email
python -m src.cli test --to your@email.com
```

### CLI Usage
```bash
# Send immediately
python -m src.cli send --to user@example.com --subject "Hi" --html "<h1>Hello</h1>"

# Enqueue for worker
python -m src.cli enqueue --to user@example.com --subject "Hi" --priority high

# Start worker
python -m src.cli worker

# Show analytics
python -m src.cli analytics

# Show configuration
python -m src.cli config
```

### API Server
```bash
# Start API server
python -c "from src import start_api; start_api(port=8080)"

# Or via module
python -m src.api
```

### Programmatic Usage
```python
from src import ZeptoMailer, get_queue, Worker, start_api

# Direct sending
mailer = ZeptoMailer()
result = mailer.send(
    to="user@example.com",
    subject="Hello",
    html="<h1>Hi</h1>"
)

# Queue-based
queue = get_queue()
job = queue.enqueue(
    to="user@example.com",
    subject="Hello",
    html="<h1>Hi</h1>",
    priority=3  # HIGH
)

# Start worker
worker = Worker()
worker.start_background()

# Campaigns
from src import get_campaign_manager, VariantType

manager = get_campaign_manager()
campaign = manager.create(
    name="Newsletter",
    subject="Weekly Update",
    html_content="<h1>Hello!</h1>",
    recipients=["user1@example.com", "user2@example.com"]
)

# A/B Testing
manager.add_variant(
    campaign.id,
    name="Subject A",
    variant_type=VariantType.SUBJECT,
    value="Weekly Update - Special Edition"
)

# Health Check
from src import get_health_monitor

monitor = get_health_monitor()
health = monitor.check_health(detailed=True)
print(health.to_dict())

# Analytics
from src import get_analytics

analytics = get_analytics()
metrics = analytics.get_metrics(days=7)
print(f"Sent: {metrics.total_sent}, Open Rate: {metrics.open_rate}%")
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/health/live` | Kubernetes liveness probe |
| GET | `/api/health/ready` | Kubernetes readiness probe |
| GET | `/api/version` | Version info |
| POST | `/api/send` | Send email immediately |
| POST | `/api/send/batch` | Send batch emails |
| POST | `/api/queue/enqueue` | Queue email |
| GET | `/api/queue/stats` | Queue statistics |
| GET | `/api/queue/jobs` | List jobs |
| GET | `/api/queue/jobs/:id` | Get job details |
| DELETE | `/api/queue/jobs/:id` | Cancel job |
| GET | `/api/analytics` | Get analytics |
| GET | `/api/campaigns` | List campaigns |
| POST | `/api/campaigns` | Create campaign |
| GET | `/api/campaigns/:id` | Get campaign |
| POST | `/api/campaigns/:id/start` | Start campaign |
| POST | `/api/webhooks/zeptomail` | Handle webhook |
| GET | `/api/metrics` | Prometheus metrics |

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ZEPOMAIL_API_KEY` | Yes | - | ZeptoMail Send Mail Token |
| `ZEPOMAIL_FROM_EMAIL` | No | noreply@example.com | Sender email |
| `ZEPOMAIL_FROM_NAME` | No | BOB Mailer | Sender name |
| `ZEPOMAIL_API_URL` | No | https://api.zeptomail.in/v1.1/email | API endpoint |
| `ENABLE_CLICK_TRACKING` | No | True | Track clicks |
| `ENABLE_OPEN_TRACKING` | No | True | Track opens |
| `RATE_LIMIT_PER_SECOND` | No | 10 | Rate limit/second |
| `RATE_LIMIT_PER_MINUTE` | No | 100 | Rate limit/minute |
| `RATE_LIMIT_PER_HOUR` | No | 1000 | Rate limit/hour |
| `MAX_RETRIES` | No | 3 | Retry attempts |
| `RETRY_DELAY` | No | 1.0 | Base retry delay (s) |
| `RETRY_BACKOFF` | No | 2.0 | Backoff multiplier |
| `WEBHOOK_SECRET` | No | - | Webhook signature secret |

---

## Important Notes

1. **ZeptoMail India Region** - API endpoint is `api.zeptomail.in` (not .com)

2. **SQLite Database** - Auto-created as `bob_mailer.db` in project root

3. **Rate Limiting** - Built-in token bucket limiter prevents API throttling

4. **Graceful Shutdown** - Worker handles SIGINT/SIGTERM properly

5. **Test Email** - Default test recipient: `recipient@example.com`

6. **psutil Optional** - Install psutil for detailed system metrics in health checks

7. **No Redis Required** - Uses SQLite for everything (memory-efficient)

---

## Version Info

- **Version**: 2.0.0 Ultimate
- **Codename**: Break Ordinary Boundaries
- **Author**: Divyanshu Singh Chouhan
- **License**: MIT
- **Last Updated**: January 2026

---

## Module Summary

| Module | Lines | Purpose |
|--------|-------|---------|
| `__init__.py` | 356 | Package exports & quick functions |
| `config.py` | 153 | Pydantic configuration |
| `database.py` | 625 | SQLite database & repositories |
| `queue.py` | 415 | Email queue system |
| `sender.py` | 550 | ZeptoMailer with retries |
| `worker.py` | 252 | Background worker daemon |
| `templates.py` | 179 | Template management |
| `cli.py` | 790 | Beautiful CLI interface |
| `api.py` | 580 | REST API server |
| `exceptions.py` | 419 | Custom exception hierarchy |
| `validators.py` | 506 | Email & content validation |
| `analytics.py` | 437 | Metrics tracking |
| `health.py` | 595 | Health monitoring |
| `preview.py` | 718 | Email preview & rendering |
| `campaigns.py` | 868 | Campaign management |
| `webhooks.py` | 596 | Webhook handler |
| **Total** | **~7,500** | Enterprise-grade email system |
