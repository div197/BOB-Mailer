# BOB Mailer - Quick Start Guide

Get up and running in 5 minutes.

---

## 1. Installation

```bash
git clone https://github.com/MirchiBada/BOB-Mailer.git
cd BOB-Mailer
pip install -r requirements.txt
```

## 2. Configuration

```bash
cp .env.example .env
```

Edit `.env` and add your ZeptoMail API key:
```bash
ZEPOMAIL_API_KEY=your_send_mail_token_here
```

Get your token from: ZeptoMail Dashboard → Mail Agents → Setup Info → Send Mail Token

## 3. Verify Setup

```bash
python -m src.cli config
```

You should see your configuration with "API Key: Configured" in green.

## 4. Send Your First Email

### Option A: CLI
```bash
python -m src.cli test --to your@email.com
```

### Option B: Python
```python
from src import send

result = send(
    to="your@email.com",
    subject="Hello from BOB!",
    html="<h1>It works!</h1>"
)

print(f"Success: {result['success']}")
```

## 5. Run Tests

```bash
python tests/test_mailer.py
```

All 17 tests should pass.

---

## Next Steps

### Start Background Worker
```bash
python -m src.cli worker
```

### Start API Server
```bash
python -m src.cli api --port 8080
```

### Start Autonomous Scheduler
```bash
python -m src.cli scheduler
```

### Check System Health
```bash
python -m src.cli health --detailed
```

---

## Troubleshooting

### "API Key not set"
Edit `.env` and ensure `ZEPOMAIL_API_KEY` is set correctly.

### "Module not found"
Run `pip install -r requirements.txt` to install dependencies.

### "401 Unauthorized"
Your API key is invalid. Regenerate it from ZeptoMail dashboard.

### "DNS resolution failed"
Check your internet connection. API uses `api.zeptomail.in`.

---

## Common Operations

| Task | Command |
|------|---------|
| Send email | `python -m src.cli send --to user@email.com --subject "Hi" --html "<p>Hello</p>"` |
| Queue email | `python -m src.cli enqueue --to user@email.com --subject "Hi" --priority high` |
| Check stats | `python -m src.cli stats` |
| View analytics | `python -m src.cli analytics` |
| View audit log | `python -m src.cli audit --stats` |
| List jobs | `python -m src.cli list --status pending` |
| Cancel job | `python -m src.cli cancel <job_id>` |

---

*BOB Mailer v2.2.0 Ultimate Stable*
