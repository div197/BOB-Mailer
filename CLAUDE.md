# CLAUDE.md - AI Assistant Guide for BOB-Mailer

**BOB = Break Ordinary Boundaries**

This document provides essential context for AI assistants working with the BOB-Mailer codebase.

## Project Overview

**BOB Mailer** is an enterprise-grade autonomous email system. It provides:
- Queue-based email processing with SQLite backend
- Automatic retries with exponential backoff
- Rate limiting
- Batch sending
- Template support
- Worker daemon for background processing
- Full CLI interface

### Philosophy
The project follows **Nishkaam Karma Yoga** (Selfless Service) and is dedicated to Surendra Singh Chouhan.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                    BOB MAILER v2.0 ARCHITECTURE                      │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   ┌──────────────┐     ┌──────────────┐     ┌──────────────┐       │
│   │    CLI       │────▶│    QUEUE     │────▶│   WORKER     │       │
│   │  (cli.py)    │     │  (SQLite)    │     │ (Background) │       │
│   └──────────────┘     └──────────────┘     └──────────────┘       │
│          │                    │                    │                │
│          │                    │                    ▼                │
│          │              ┌─────┴─────┐       ┌──────────────┐       │
│          │              │  DATABASE │       │   SENDER     │       │
│          │              │ (SQLite)  │       │ (ZeptoMail)  │       │
│          │              └───────────┘       └──────────────┘       │
│          │                                         │                │
│          ▼                                         ▼                │
│   ┌──────────────┐                         ┌──────────────┐        │
│   │  TEMPLATES   │                         │  ZEPTOMAIL   │        │
│   │  (Markdown)  │                         │  API (.in)   │        │
│   └──────────────┘                         └──────────────┘        │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Codebase Structure

```
BOB-Mailer/
├── src/                    # Main source code
│   ├── __init__.py         # Package exports (v2.0.0)
│   ├── config.py           # Configuration (Pydantic)
│   ├── database.py         # SQLite database + repositories
│   ├── queue.py            # Email queue system
│   ├── sender.py           # ZeptoMailer with retry logic
│   ├── worker.py           # Background worker daemon
│   ├── templates.py        # Template manager
│   └── cli.py              # Command-line interface
├── tests/
│   └── test_mailer.py      # Test suite (8 tests)
├── docs/                   # Documentation
│   ├── API-REFERENCE.md
│   ├── SETUP-GUIDE.md
│   └── ZEPTOMAIL-API.md
├── templates/              # Email templates (auto-created)
├── requirements.txt        # Python dependencies
├── .env                    # Configuration (gitignored)
├── .env.example            # Environment template
├── bob_mailer.db           # SQLite database (auto-created)
├── README.md
├── CLAUDE.md               # This file
└── LICENSE
```

---

## Key Components

### `src/config.py` - Configuration
- **Pydantic BaseSettings** for type-safe config
- Auto-loads from `.env` file
- Key settings:
  - `zepomail_api_key` - API token (required)
  - `zepomail_api_url` - API endpoint (`https://api.zeptomail.in/v1.1/email`)
  - Rate limiting, retries, tracking options

### `src/database.py` - SQLite Database
- **Database** class - thread-safe SQLite with WAL mode
- **JobRepository** - CRUD for email jobs
- **RateLimiter** - Token bucket rate limiting
- Tables: `email_jobs`, `email_events`, `statistics`, `rate_limits`

### `src/queue.py` - Queue System
- **EmailQueue** class - high-level queue API
- Methods:
  - `enqueue()` - Add single email
  - `enqueue_batch()` - Add batch with personalization
  - `dequeue()` - Get next job (respects rate limits)
  - `complete()` / `fail()` - Mark job status
- Priority levels: CRITICAL(1), HIGH(3), NORMAL(5), LOW(7), BULK(9)

### `src/sender.py` - ZeptoMailer
- **ZeptoMailer** class - email sending
- Features:
  - Automatic retries with exponential backoff
  - HTTP session with retry strategy
  - Batch sending support
  - Template integration
- Methods:
  - `send()` - Send single email
  - `send_batch()` - Send multiple emails
  - `send_template()` - Send using template

### `src/worker.py` - Background Worker
- **Worker** class - processes queue in background
- Features:
  - Graceful shutdown (SIGINT/SIGTERM)
  - Configurable poll interval
  - Event callbacks
- Can run blocking or in background thread

### `src/cli.py` - Command Line Interface
Commands:
- `bob send` - Send email immediately
- `bob enqueue` - Add to queue
- `bob worker` - Start worker daemon
- `bob stats` - Show queue statistics
- `bob list` - List jobs
- `bob status <id>` - Check job status
- `bob cancel <id>` - Cancel job
- `bob test` - Send test email
- `bob config` - Show configuration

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

# Send test email
python -m src.sender
# or
python -m src.cli test --to your@email.com
```

### CLI Usage
```bash
# Send immediately
python -m src.cli send --to user@example.com --subject "Hi" --html "<h1>Hello</h1>"

# Enqueue for worker
python -m src.cli enqueue --to user@example.com --subject "Hi" --html "<h1>Hello</h1>" --priority high

# Start worker
python -m src.cli worker

# Check stats
python -m src.cli stats
```

### Programmatic Usage
```python
from src import ZeptoMailer, get_queue, Worker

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

# Start worker in background
worker = Worker()
worker.start_background()
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ZEPOMAIL_API_KEY` | Yes | - | ZeptoMail Send Mail Token |
| `ZEPOMAIL_FROM_EMAIL` | No | noreply@example.com | Sender email |
| `ZEPOMAIL_FROM_NAME` | No | BOB Mailer | Sender name |
| `ZEPOMAIL_API_URL` | No | https://api.zeptomail.in/v1.1/email | API endpoint (India) |
| `ENABLE_CLICK_TRACKING` | No | True | Track link clicks |
| `ENABLE_OPEN_TRACKING` | No | True | Track email opens |
| `RATE_LIMIT_PER_SECOND` | No | 10 | Rate limit per second |
| `RATE_LIMIT_PER_MINUTE` | No | 100 | Rate limit per minute |
| `MAX_RETRIES` | No | 3 | Retry attempts on failure |
| `RETRY_DELAY` | No | 1.0 | Base retry delay (seconds) |
| `RETRY_BACKOFF` | No | 2.0 | Exponential backoff multiplier |

---

## Return Values

All send operations return:
```python
{
    "success": bool,         # True if sent
    "status_code": int,      # HTTP status (201 = success)
    "request_id": str,       # ZeptoMail tracking ID
    "message": str,          # Human-readable message
    "data": dict,            # API response data
    "error": dict            # Error details if failed
}
```

---

## Job Status Flow

```
PENDING ──▶ PROCESSING ──▶ COMPLETED
    │              │
    │              ▼
    │          FAILED (retry?)
    │              │
    │              ▼
    └─────▶ SCHEDULED (retry delay)
              │
              ▼
           PENDING
```

---

## Common Tasks

### Adding a New Template
```python
# In src/templates.py DEFAULT_TEMPLATES dict
"my_template": """# Title
Dear {{name}},
Content here...
"""
```

### Sending Batch Emails
```python
queue = get_queue()
batch_id, jobs = queue.enqueue_batch(
    recipients=[
        {"email": "user1@example.com", "name": "User 1"},
        {"email": "user2@example.com", "name": "User 2"},
    ],
    subject="Hello {name}!",
    html="<p>Hi {name}, welcome!</p>"
)
```

### Custom Retry Logic
```python
mailer = ZeptoMailer()
result = mailer.send(..., retry=False)  # Disable auto-retry
```

---

## Important Notes

1. **ZeptoMail India Region** - API endpoint is `api.zeptomail.in` (not .com)

2. **SQLite Database** - Auto-created as `bob_mailer.db` in project root

3. **Rate Limiting** - Built-in token bucket limiter prevents API throttling

4. **Graceful Shutdown** - Worker handles SIGINT/SIGTERM properly

5. **Test Email** - Default test recipient: `recipient@example.com`

---

## Version Info

- **Version**: 2.0.0
- **Codename**: Break Ordinary Boundaries
- **Author**: Divyanshu Singh Chouhan
- **License**: MIT
- **Last Updated**: January 2026
