# BOB Mailer v3.0.0 - CLI Reference

Reference for the v3 CLI commands. Use `uv run bob-mailer ...` after
installation, or `python -m src.cli ...` from the repository root.

---

## Global Options

```bash
python -m src.cli [OPTIONS] COMMAND [ARGS]

Options:
  -v, --verbose    Enable verbose logging
  --no-color       Disable colored output
  --version        Show version
  -h, --help       Show help
```

---

## Commands

### send
Send email immediately (synchronous).

```bash
python -m src.cli send --to EMAIL --subject TEXT [OPTIONS]

Required:
  --to, -t EMAIL        Recipient email address
  --subject, -s TEXT    Email subject line

Optional:
  --html TEXT           HTML body content
  --text TEXT           Plain text body
  --from-email TEXT     Override sender email
  --from-name TEXT      Override sender name
  --no-tracking         Disable click/open tracking
```

**Example:**
```bash
python -m src.cli send \
  --to user@example.com \
  --subject "Welcome!" \
  --html "<h1>Hello</h1><p>Welcome aboard!</p>"
```

---

### enqueue
Add email to queue for background processing.

```bash
python -m src.cli enqueue --to EMAIL --subject TEXT [OPTIONS]

Required:
  --to, -t EMAIL        Recipient email address
  --subject, -s TEXT    Email subject line

Optional:
  --html TEXT           HTML body content
  --text TEXT           Plain text body
  --priority, -p LEVEL  Priority: critical, high, normal, low, bulk
                        Default: normal
```

**Example:**
```bash
python -m src.cli enqueue \
  --to user@example.com \
  --subject "Order Confirmation" \
  --html "<h1>Order #123</h1>" \
  --priority high
```

---

### worker
Start background worker to process email queue.

```bash
python -m src.cli worker [OPTIONS]

Options:
  --interval, -i SECONDS    Poll interval (default: 1.0)
  --max-jobs, -m COUNT      Max jobs per cycle (default: 10)
```

**Example:**
```bash
python -m src.cli worker --interval 2 --max-jobs 20
```

Press Ctrl+C to stop gracefully.

---

### api
Start REST API server.

```bash
python -m src.cli api [OPTIONS]

Options:
  --host, -H ADDRESS    Host to bind (default: 127.0.0.1)
  --port, -p PORT       Port number (default: 8080)
```

**Example:**
```bash
python -m src.cli api --host 127.0.0.1 --port 3000
```

The default bind is loopback. Configure `API_AUTH_TOKEN` for operational API
routes; liveness, readiness, and version probes remain public. Use either
`Authorization: Bearer <token>` or `X-API-Key: <token>` for protected calls.

---

### scheduler
Start autonomous scheduler (v3.0.0).

```bash
python -m src.cli scheduler [OPTIONS]

Options:
  --interval, -i SECONDS    Tick interval (default: 10.0)
```

**Example:**
```bash
python -m src.cli scheduler --interval 5
```

Runs these autonomous tasks:
- Campaign auto-start (every 60s)
- Campaign completion check (every 5m)
- Job cleanup (every 1h)
- Bounce processing (every 5m)
- Health monitoring (every 60s)
- Stale job recovery (every 2m)

---

### health
Show system health status.

```bash
python -m src.cli health [OPTIONS]

Options:
  --detailed, -d    Show detailed health info
```

**Example:**
```bash
python -m src.cli health --detailed
```

Shows status of: database, queue, API, rate limiter.

---

### stats
Show queue statistics.

```bash
python -m src.cli stats
```

Displays:
- Total jobs by status (pending, processing, submitted, failed)
- Last 7 days performance metrics
- Visual bar charts

---

### analytics
Show analytics dashboard.

```bash
python -m src.cli analytics
```

Displays:
- Today's metrics (sent, delivered, opened, clicked)
- This week's rates (delivery, open, click)
- 7-day trend visualization

---

### audit
View audit log (v3.0.0).

```bash
python -m src.cli audit [OPTIONS]

Options:
  --action, -a TEXT       Filter by action (e.g., email.sent)
  --component, -c TEXT    Filter by component
  --severity, -s LEVEL    Filter: debug, info, warning, error, critical
  --limit, -l COUNT       Max entries (default: 50)
  --stats                 Show stats summary
```

**Examples:**
```bash
# Show recent audit entries
python -m src.cli audit

# Filter by action
python -m src.cli audit --action email.sent

# Show with stats
python -m src.cli audit --stats --severity error
```

---

### test
Send test email.

```bash
python -m src.cli test [OPTIONS]

Options:
  --to, -t EMAIL    Approved test recipient (required)
```

**Example:**
```bash
python -m src.cli test --to your@email.com
```

---

### config
Show current configuration.

```bash
python -m src.cli config
```

Displays non-secret settings and whether credentials are configured. Secret
values are never printed.

---

### version
Show version information.

```bash
python -m src.cli version
```

---

### list
List jobs in queue.

```bash
python -m src.cli list [OPTIONS]

Options:
  --status TEXT     Filter by status
  --limit, -l NUM   Max jobs to show (default: 20)
```

**Examples:**
```bash
# List all jobs
python -m src.cli list

# List only pending
python -m src.cli list --status pending

# List more
python -m src.cli list --limit 50
```

---

### status
Check specific job status.

```bash
python -m src.cli status JOB_ID
```

**Example:**
```bash
python -m src.cli status abc12345-1234-5678-9012-abcdef123456
```

---

### cancel
Cancel a pending/scheduled job.

```bash
python -m src.cli cancel JOB_ID
```

**Example:**
```bash
python -m src.cli cancel abc12345-1234-5678-9012-abcdef123456
```

Only works for jobs that haven't started processing yet.

---

### cleanup
Delete old completed jobs.

```bash
python -m src.cli cleanup [OPTIONS]

Options:
  --days, -d NUM    Delete jobs older than N days (default: 30)
```

**Example:**
```bash
python -m src.cli cleanup --days 7
```

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Error |
| 130 | Interrupted (Ctrl+C) |

---

## Examples

### Production Workflow

```bash
# Terminal 1: Start worker
python -m src.cli worker

# Terminal 2: Start API
python -m src.cli api --port 8080

# Terminal 3: Start scheduler
python -m src.cli scheduler

# Terminal 4: Monitor
python -m src.cli stats
python -m src.cli health --detailed
```

### Batch Operations

```bash
# Queue multiple emails
python -m src.cli enqueue --to user1@example.com --subject "Hi" --html "<p>Hello 1</p>"
python -m src.cli enqueue --to user2@example.com --subject "Hi" --html "<p>Hello 2</p>"
python -m src.cli enqueue --to user3@example.com --subject "Hi" --html "<p>Hello 3</p>"

# Check queue
python -m src.cli stats

# Start worker to process
python -m src.cli worker
```

---

*BOB Mailer v3.0.0 — Stithaprajna*
