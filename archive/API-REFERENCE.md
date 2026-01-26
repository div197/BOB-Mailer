# BOB Mailer - Complete API Reference

## Class: ZeptoMailer

### Initialization

```python
from src import ZeptoMailer

# Initialize with default settings (from .env)
mailer = ZeptoMailer()

# Or initialize with custom settings
mailer = ZeptoMailer(
    api_key="your-send-mail-token",
    from_email="custom@example.com",
    from_name="Custom Sender"
)
```

### Methods

#### send()

Send email via ZeptoMail API.

**Parameters:**
- `to` (str | List[str]): Recipient email(s)
- `subject` (str): Email subject
- `html` (str): HTML email body
- `text` (str, optional): Plain text fallback
- `from_email` (str, optional): Override sender email
- `from_name` (str, optional): Override sender name
- `cc` (List[str], optional): CC recipients
- `bcc` (List[str], optional): BCC recipients
- `reply_to` (str, optional): Reply-to address
- `track_clicks` (bool, optional): Enable click tracking
- `track_opens` (bool, optional): Enable open tracking
- `client_reference` (str, optional): Unique reference
- `attachments` (List[Dict], optional): Email attachments

**Returns:**
```python
{
    "status_code": 200,
    "success": True,
    "request_id": "unique-request-id",
    "message": "success",
    "data": [...]
}
```

**Example:**
```python
result = mailer.send(
    to="student@example.com",
    subject="Welcome to ABC Steps",
    html="<h1>Welcome!</h1>",
    track_clicks=True,
    track_opens=True
)

if result['success']:
    print(f"Email sent! Request ID: {result['request_id']}")
```

#### send_template()

Send email using template.

**Parameters:**
- `to` (str | List[str]): Recipient email(s)
- `template` (str): Template name
- `data` (Dict): Template variables
- `**kwargs`: Additional arguments passed to send()

**Example:**
```python
result = mailer.send_template(
    to="student@example.com",
    template="ncert_update",
    data={
        "student_name": "Aadesh",
        "class": 10,
        "subject": "Chapter 5 Added",
        "chapter_url": "https://abcsteps.com/chapter5"
    }
)
```

---

## Class: TemplateManager

### Methods

#### render()

Render template with data.

**Parameters:**
- `template_name` (str): Template name (without extension)
- `data` (Dict): Template variables
- `format` (str): Output format ("html" or "text")

**Example:**
```python
from src import TemplateManager

tm = TemplateManager()
html = tm.render("welcome", {"name": "Student"}, format="html")
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ZEPOMAIL_API_KEY` | Yes | - | ZeptoMail Send Mail Token |
| `ZEPOMAIL_FROM_EMAIL` | No | noreply@example.com | Sender email |
| `ZEPOMAIL_FROM_NAME` | No | Divyanshu (ABC Steps) | Sender name |
| `ENABLE_CLICK_TRACKING` | No | True | Default click tracking |
| `ENABLE_OPEN_TRACKING` | No | True | Default open tracking |

---

## Error Handling

```python
try:
    result = mailer.send(...)
    if result['success']:
        print("Sent!")
    else:
        print(f"Failed: {result['message']}")
except ValueError as e:
    print(f"Configuration error: {e}")
except requests.RequestException as e:
    print(f"Network error: {e}")
```

---

**जय श्री कृष्ण!** 🙏
