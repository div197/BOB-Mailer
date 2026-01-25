# CLAUDE.md - AI Assistant Guide for BOB-Mailer

This document provides essential context for AI assistants working with the BOB-Mailer codebase.

## Project Overview

**BOB Mailer** is a specialized email/notification system for the BOB-Suru Educational Ecosystem. It is optimized exclusively for **ZeptoMail API** integration (2026).

### Purpose
- Send educational notifications to students
- Deliver daily current affairs via email
- Notify about exam updates, admit cards, and results
- Queue-based email processing (planned)
- Template management system

### Philosophy
The project follows **Nishkaam Karma Yoga** (Selfless Service) and is dedicated to Surendra Singh Chouhan.

---

## Codebase Structure

```
BOB-Mailer/
├── src/                    # Main source code
│   ├── __init__.py         # Package exports (ZeptoMailer, Mailer, TemplateManager, Settings)
│   ├── config.py           # Configuration via Pydantic BaseSettings
│   ├── sender.py           # ZeptoMailer class - email sending via ZeptoMail API
│   └── templates.py        # TemplateManager - Markdown to HTML templates
├── tests/
│   └── test_mailer.py      # Test suite (5 tests)
├── docs/                   # Documentation
│   ├── API-REFERENCE.md    # Complete API docs
│   ├── SETUP-GUIDE.md      # Installation guide
│   └── ZEPTOMAIL-API.md    # ZeptoMail API reference
├── requirements.txt        # Python dependencies
├── .env.example            # Environment template
├── README.md               # Project documentation
└── LICENSE                 # MIT License
```

---

## Key Files and Components

### `src/config.py`
- Uses **Pydantic BaseSettings** for type-safe configuration
- Loads from `.env` file automatically
- Global singleton: `settings = Settings()`
- Key settings:
  - `zepomail_api_key` - ZeptoMail API token (required)
  - `zepomail_from_email` - Sender email address
  - `zepomail_from_name` - Sender display name
  - `enable_click_tracking` / `enable_open_tracking` - Analytics

### `src/sender.py`
- **ZeptoMailer** class - main email sending functionality
- Methods:
  - `send()` - Send email with full control (to, subject, html, cc, bcc, attachments, etc.)
  - `send_template()` - Send using template name and data
  - `_build_payload()` - Internal: builds ZeptoMail API request
  - `_send_request()` - Internal: HTTP request to ZeptoMail
- `Mailer` is an alias for `ZeptoMailer` (backward compatibility)

### `src/templates.py`
- **TemplateManager** class - handles Markdown templates
- Methods:
  - `render()` - Render template with Jinja2 + convert to HTML
  - `create_template()` - Create new template file
  - `list_templates()` - List available templates
- Predefined templates in `DEFAULT_TEMPLATES` dict:
  - `ncert_update` - New content notifications
  - `exam_notification` - Exam-related notices
  - `daily_current_affairs` - Daily news digest

---

## Development Commands

### Setup
```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your ZeptoMail API key
```

### Testing
```bash
# Run the test suite
python tests/test_mailer.py

# Run with pytest (if installed)
pytest tests/

# Run with coverage
pytest --cov=src tests/

# Quick import test
python -c "from src import ZeptoMailer; print('OK')"

# Send test email
python -m src.sender
```

### Development Workflow
```bash
# 1. Create feature branch
git checkout -b feature/your-feature

# 2. Make changes and test
python tests/test_mailer.py

# 3. Commit changes
git add .
git commit -m "feat: add your feature"

# 4. Push
git push origin feature/your-feature
```

---

## Code Conventions

### Module Structure
- Each module starts with a docstring including dedication and philosophy
- Clear separation: config, sender, templates

### Type Hints
- All public methods have full type annotations
- Use `Optional[T]` for optional parameters
- Use `Union[str, List[str]]` for flexible inputs

### Return Values
Email send operations return a consistent dict:
```python
{
    "status_code": int,      # HTTP status
    "success": bool,         # True if sent
    "request_id": str,       # ZeptoMail tracking ID
    "message": str,          # Human-readable message
    "data": Any,             # Response payload
    "error": Any             # Error details if failed
}
```

### Error Handling
- `ValueError` for configuration errors (missing API key)
- `requests.RequestException` for network issues
- All errors logged via `structlog`

### Naming Conventions
- Classes: PascalCase (`ZeptoMailer`, `TemplateManager`)
- Methods: snake_case (`send_template`, `_build_payload`)
- Private methods: underscore prefix (`_send_request`)
- Constants: UPPER_SNAKE_CASE (`DEFAULT_TEMPLATES`)

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ZEPOMAIL_API_KEY` | Yes | - | ZeptoMail Send Mail Token |
| `ZEPOMAIL_FROM_EMAIL` | No | noreply@example.com | Sender email |
| `ZEPOMAIL_FROM_NAME` | No | Divyanshu (ABC Steps) | Sender name |
| `ZEPOMAIL_API_URL` | No | https://api.zeptomail.com/v1.1/email | API endpoint |
| `ENABLE_CLICK_TRACKING` | No | True | Track link clicks |
| `ENABLE_OPEN_TRACKING` | No | True | Track email opens |
| `DEBUG` | No | False | Debug mode |
| `LOG_LEVEL` | No | INFO | Logging level |

---

## Dependencies

Core (required):
- `pydantic>=2.5.0` - Settings validation
- `pydantic-settings>=2.1.0` - .env file loading
- `requests>=2.31.0` - HTTP client
- `jinja2>=3.1.2` - Template rendering
- `markdown>=3.5.1` - Markdown to HTML

Optional:
- `premailer` - CSS inlining for emails
- `structlog` - Structured logging
- `pytest` - Testing framework

---

## Common Tasks for AI Assistants

### Adding a New Template
1. Add to `DEFAULT_TEMPLATES` in `src/templates.py`
2. Or create a `.md` file in the `templates/` directory
3. Use Jinja2 syntax: `{{variable}}` for interpolation

### Modifying Email Sending
1. Main logic is in `ZeptoMailer.send()` in `src/sender.py`
2. Payload construction in `_build_payload()`
3. HTTP request in `_send_request()`

### Adding Configuration
1. Add field to `Settings` class in `src/config.py`
2. Add to `.env.example` with documentation
3. Access via `settings.your_field`

### Running Tests
Always run `python tests/test_mailer.py` after changes to verify:
1. Configuration loads correctly
2. Module imports work
3. Mailer initializes
4. TemplateManager works
5. Payload building succeeds

---

## API Quick Reference

### Send Email
```python
from src import ZeptoMailer

mailer = ZeptoMailer()
result = mailer.send(
    to="recipient@example.com",
    subject="Subject Line",
    html="<h1>HTML Content</h1>",
    track_clicks=True,
    track_opens=True
)
```

### Send with Template
```python
result = mailer.send_template(
    to="student@example.com",
    template="ncert_update",
    data={
        "student_name": "Name",
        "chapter_name": "Chapter",
        "class": 10,
        "subject": "Mathematics"
    }
)
```

### Check Result
```python
if result['success']:
    print(f"Sent! ID: {result['request_id']}")
else:
    print(f"Failed: {result['message']}")
```

---

## Important Notes

1. **ZeptoMail Only** - This codebase is optimized exclusively for ZeptoMail. No multi-provider complexity.

2. **API Key Required** - The `ZEPOMAIL_API_KEY` must be set in `.env` or passed to `ZeptoMailer()`.

3. **Queue System Planned** - Queue functionality (Redis/Celery) is planned but not yet implemented.

4. **NCERT Integration** - Optional integration with NCERT Classes service is supported but not active.

5. **No Scripts Directory** - Despite README mentioning `scripts/`, it doesn't exist. Setup is done manually.

---

## Version Info

- **Version**: 1.0.0
- **Author**: Divyanshu Singh Chouhan
- **License**: MIT
- **Last Updated**: January 2026
