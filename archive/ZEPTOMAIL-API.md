# BOB Mailer - State-of-the-Art ZeptoMail Integration

## 📊 Official ZeptoMail API Documentation (2026)

### Request Details
- **API URL**: `https://api.zeptomail.com/v1.1/email`
- **Method**: POST
- **Authorization**: `zoho-enczapikey <send_mail_token>`
- **Content-Type**: `application/json`

### Your Current Credentials
- **Send Mail Token**: `<REDACTED — store only in untracked .env or secret manager>`
- **Sender Email**: `noreply@example.com`
- **Hosted Region**: `zeptomail.zoho.in`
- **Status**: ✅ Active

### Request Structure
```json
{
  "from": {
    "address": "noreply@example.com",
    "name": "ABC Steps"
  },
  "to": [{
    "email_address": {
      "address": "recipient@example.com",
      "name": "Recipient Name"
    }
  }],
  "subject": "Email Subject",
  "htmlbody": "<div>Email content in HTML</div>",
  "track_clicks": true,
  "track_opens": true,
  "client_reference": "unique-ref-123"
}
```

### Features Supported
✅ Click tracking
✅ Open tracking
✅ CC/BCC recipients
✅ Reply-to handling
✅ Attachments (base64 or file cache)
✅ Inline images
✅ MIME headers
✅ Client reference for tracking

### Success Response
```json
{
  "data": [{
    "code": "200",
    "additional_info": {},
    "message": "Email sent successfully"
  }],
  "message": "success",
  "request_id": "unique-request-id",
  "object": "email"
}
```

### HTTP Status Codes
- **2xx** - Success
- **4xx** - Client error (action needed)
- **5xx** - Server error (ZeptoMail to fix)

### Important Notes
⚠️ **Transaction emails only** - Not for bulk/marketing emails
⚠️ Verified domain required for sender address
⚠️ Max attachment size: 20MB
⚠️ Supported formats: Most common file types (check docs for exclusions)

---

## Integration with NCERT Classes

```python
from bob_mailer import ZeptoMailer

mailer = ZeptoMailer()

# Send NCERT update notification
mailer.send(
    to="student@example.com",
    subject="New NCERT Content: Chapter 5 - Trigonometry",
    html="<h1>Chapter Added</h1><p>New content available for study.</p>",
    student_name="Aadesh",
    track_clicks=True,
    track_opens=True
)
```
