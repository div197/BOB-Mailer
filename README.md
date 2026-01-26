# BOB Mailer v2.3.0 Beta

> **Break Ordinary Boundaries**
>
> Enterprise-Grade Autonomous Email System
>
> *"न हि ज्ञानेन सदृशं पवित्रमिह विद्यते"*
>
> Dedicated to: Surendra Singh Chouhan
> Philosophy: Nishkaam Karma Yoga (Selfless Service)

---

## Overview

**BOB Mailer** is an enterprise-grade autonomous email system built for scale and reliability. It provides a complete solution for email delivery, queue management, campaign handling, analytics, and more.

### Key Features

- **Queue-based Processing** - SQLite-backed job queue with priorities
- **Automatic Retries** - Exponential backoff for failed deliveries
- **Rate Limiting** - Token bucket algorithm prevents API throttling
- **Batch Sending** - Efficient bulk email delivery
- **Template Support** - Markdown/HTML templates with personalization
- **Worker Daemon** - Background processing with graceful shutdown
- **Campaign Management** - Full campaign system with A/B testing
- **Analytics & Metrics** - Email tracking and Prometheus-compatible metrics
- **Health Monitoring** - System health checks and K8s probes
- **REST API** - Complete API server (no external dependencies)
- **Webhook Handler** - Process delivery events from ZeptoMail
- **Beautiful CLI** - Colorful command-line interface

### v2.2.0 Autonomous Features

- **Autonomous Scheduler** - Self-operating campaign execution and cleanup
- **Self-Healing Worker** - Automatic stale job recovery
- **Bounce Processing** - Automatic suppression list management
- **Campaign Auto-Complete** - Detects and marks completed campaigns
- **Audit Logging** - Comprehensive trail of all operations
- **Input Sanitization** - Security at all entry points

### v2.3.0 Beta Features

- **Fixed Scheduler Bugs** - Datetime parsing and database connection issues resolved
- **Fixed Health Monitor** - Database and rate limiter checks now work correctly
- **Bounce Suppression Integration** - Worker now checks suppression list before sending
- **Full Campaign CLI** - Complete CLI for campaign management (list, create, show, start, pause, resume, delete, add-recipient, add-variant)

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

## Quick Start

### Installation

```bash
# Clone repository
git clone https://github.com/MirchiBada/BOB-Mailer.git
cd BOB-Mailer

# Install dependencies
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your ZeptoMail API key
```

### Configuration

```bash
# Required environment variables
ZEPOMAIL_API_KEY=your_api_key_here
ZEPOMAIL_FROM_EMAIL=your-sender@domain.com
```

### Basic Usage

```python
from src import send, enqueue, start_worker

# Send email immediately
result = send(
    to="user@example.com",
    subject="Hello from BOB!",
    html="<h1>Welcome!</h1><p>Your account is ready.</p>"
)

# Or queue for background processing
job = enqueue(
    to="user@example.com",
    subject="Hello from BOB!",
    html="<h1>Welcome!</h1>",
    priority=3  # HIGH priority
)

# Start worker (run in separate terminal)
start_worker()
```

### CLI Usage

```bash
# Send test email
python -m src.cli test --to your@email.com

# Send immediately
python -m src.cli send --to user@example.com --subject "Hi" --html "<h1>Hello</h1>"

# Queue for worker
python -m src.cli enqueue --to user@example.com --subject "Hi" --priority high

# Start background worker
python -m src.cli worker

# Start REST API server
python -m src.cli api --port 8080

# Show system health
python -m src.cli health --detailed

# Show statistics
python -m src.cli stats

# Show analytics
python -m src.cli analytics

# Show configuration
python -m src.cli config

# Start autonomous scheduler (v2.2.0)
python -m src.cli scheduler

# View audit log (v2.2.0)
python -m src.cli audit --stats
```

### API Server

```python
from src import start_api

# Start REST API server
start_api(port=8080)

# Or via CLI
# python -m src.cli api --port 8080
```

API Endpoints:
- `GET /api/health` - Health check
- `GET /api/version` - Version info
- `POST /api/send` - Send email
- `POST /api/queue/enqueue` - Queue email
- `GET /api/queue/stats` - Queue statistics
- `GET /api/analytics` - Analytics data
- `GET /api/metrics` - Prometheus metrics

---

## Project Structure

```
BOB-Mailer/
├── src/                       # Main source code (~9,000 lines)
│   ├── __init__.py            # Package exports
│   ├── config.py              # Configuration (Pydantic)
│   ├── database.py            # SQLite database
│   ├── queue.py               # Email queue system
│   ├── sender.py              # ZeptoMailer
│   ├── worker.py              # Background worker
│   ├── templates.py           # Template manager
│   ├── cli.py                 # CLI interface
│   ├── api.py                 # REST API server
│   ├── exceptions.py          # Exception hierarchy
│   ├── validators.py          # Email validation
│   ├── analytics.py           # Metrics tracking
│   ├── health.py              # Health monitoring
│   ├── preview.py             # Email preview
│   ├── campaigns.py           # Campaign management
│   ├── webhooks.py            # Webhook handler
│   ├── scheduler.py           # Autonomous scheduler (v2.2.0)
│   ├── audit.py               # Audit logging (v2.2.0)
│   └── sanitize.py            # Input sanitization (v2.2.0)
├── tests/
│   └── test_mailer.py         # Test suite (17 tests)
├── docs/                      # Documentation
├── templates/                 # Email templates
├── requirements.txt           # Dependencies
├── .env.example               # Environment template
├── CLAUDE.md                  # AI assistant guide
└── README.md                  # This file
```

---

## Testing

```bash
# Run comprehensive test suite (17 tests)
python tests/test_mailer.py

# Output:
# ======================================================================
#   BOB Mailer - Test Suite v2.0 Ultimate
#   Break Ordinary Boundaries
#   Republic Day Edition - 26 January 2026
# ======================================================================
# ...
# Total: 17/17 tests passed (100.0%)
# ✓ All tests passed! BOB Mailer v2.0 Ultimate is ready!
```

---

## Campaign Management

```python
from src import get_campaign_manager, VariantType

manager = get_campaign_manager()

# Create campaign
campaign = manager.create(
    name="Weekly Newsletter",
    subject="Weekly Update",
    html_content="<h1>This Week at BOB</h1>...",
    recipients=["user1@example.com", "user2@example.com"]
)

# Add A/B test variant
manager.add_variant(
    campaign.id,
    name="Subject B",
    variant_type=VariantType.SUBJECT,
    value="Special Edition: Weekly Update"
)

# Start campaign
manager.start(campaign.id)

# Get results
results = manager.calculate_ab_results(campaign.id)
print(f"Winner: {results['winner']['name']}")
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ZEPOMAIL_API_KEY` | Yes | - | ZeptoMail API Token |
| `ZEPOMAIL_FROM_EMAIL` | No | noreply@example.com | Sender email |
| `ZEPOMAIL_FROM_NAME` | No | BOB Mailer | Sender name |
| `ZEPOMAIL_API_URL` | No | https://api.zeptomail.in/v1.1/email | API endpoint |
| `RATE_LIMIT_PER_SECOND` | No | 10 | Rate limit per second |
| `RATE_LIMIT_PER_MINUTE` | No | 100 | Rate limit per minute |
| `MAX_RETRIES` | No | 3 | Retry attempts |
| `RETRY_DELAY` | No | 1.0 | Base retry delay (seconds) |

---

## Philosophy

> *"कर्मण्येवाधिकारस्ते मा फलेषु कदाचन"*
> "You have the right to action alone, never to its fruits"

This project follows **Nishkaam Karma Yoga**:
- Selfless service
- Quality communication
- Ethical email practices
- Transparent opt-in/opt-out

---

## Technical Notes

1. **ZeptoMail India Region** - Uses `api.zeptomail.in` (not .com)
2. **No Redis Required** - SQLite handles everything
3. **No External Dependencies** for API - Uses Python's http.server
4. **Graceful Shutdown** - Worker handles SIGINT/SIGTERM

---

## License

MIT License - See LICENSE file for details

---

## Contact

- **Dedicated to**: Surendra Singh Chouhan
- **Lead Developer**: Divyanshu Singh Chouhan
- **Repository**: https://github.com/MirchiBada/BOB-Mailer

---

**जय श्रीकृष्ण!**

*Version: 2.3.0 Beta*
*Last Updated: 26 January 2026*
