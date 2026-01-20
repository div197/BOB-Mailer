# BOB Mailer 📧

> **Specialized Email/Notification System for BOB-Suru Educational Ecosystem**
>
> *"न हि ज्ञानेन सदृशं पवित्रमिह विद्यते"*
>
> Dedicated to: Surendra Singh Chouhan
> Philosophy: Nishkaam Karma Yoga (Selfless Service)

---

## 🕉️ Project Vision

**BOB Mailer** is a specialized email and notification system designed to serve the educational ecosystem. It may integrate with NCERT Classes service when needed.

### Purpose

- Send educational notifications to students
- Deliver daily current affairs via email
- Notify about exam updates, admit cards, results
- Support WhatsApp/Telegram integration (future)
- Queue-based email processing
- Template management system

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    BOB MAILER ARCHITECTURE                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  NCERT CLASSES (Optional Integration)                            │
│       │                                                         │
│       ↓                                                         │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐   │
│  │   QUEUE      │────▶│  WORKER      │────▶│   SENDER     │   │
│  │  (Redis/DB)  │     │  (Python)    │     │ (SMTP/API)   │   │
│  └──────────────┘     └──────────────┘     └──────────────┘   │
│                                 │                  │            │
│                                 ↓                  ↓            │
│                        ┌──────────────┐     ┌──────────────┐   │
│                        │  TEMPLATES   │     │   EMAIL      │   │
│                        │  (Markdown)  │     │  PROVIDERS   │   │
│                        └──────────────┘     │ • ZeptoMail  │   │
│                                             │ • SendGrid   │   │
│                                             │ • AWS SES    │   │
│                                             └──────────────┘   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📁 Project Structure

```
bob-mailer/
├── src/                    # Source code
│   ├── __init__.py
│   ├── queue.py            # Queue management
│   ├── worker.py           # Email worker
│   ├── sender.py           # Email sender (SMTP/API)
│   ├── templates.py        # Template manager
│   └── config.py           # Configuration
├── tests/                  # Tests
│   └── test_mailer.py
├── docs/                   # Documentation
│   └── API.md
├── scripts/                # Utility scripts
│   └── setup.sh
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variables template
├── .gitignore              # Git ignore rules
├── README.md               # This file
└── LICENSE                 # MIT License
```

---

## 🚀 Quick Start

### 1. Installation

```bash
# Clone repository
git clone https://github.com/MirchiBada/BOB-Mailer.git
cd BOB-Mailer

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration

```bash
# Copy environment template
cp .env.example .env

# Edit with your credentials
nano .env
```

### 3. Run

```bash
# Start email worker
python src/worker.py

# Send test email
python -m src.sender --test
```

---

## 📧 Features

### Current
- [ ] Queue-based email processing
- [ ] Multiple email providers (ZeptoMail, SendGrid, AWS SES)
- [ ] Template system (Markdown → HTML)
- [ ] Email verification and bounce handling
- [ ] Rate limiting and throttling
- [ ] Webhook notifications

### Future
- [ ] NCERT Classes integration
- [ ] WhatsApp notifications
- [ ] Telegram bot integration
- [ ] Email analytics dashboard
- [ ] A/B testing for email templates

---

## 🔧 Environment Variables

```bash
# Email Provider
SMTP_HOST=smtp.zepomail.com
SMTP_PORT=587
SMTP_USER=your-email@example.com
SMTP_PASS=your-password

# API Keys
ZEPOMAIL_API_KEY=your_api_key
SENDGRID_API_KEY=your_api_key

# Queue
REDIS_URL=redis://localhost:6379/0

# App
DEBUG=False
LOG_LEVEL=INFO
```

---

## 📊 Integration with NCERT Classes

```python
# Example integration
from bob_mailer import Mailer

mailer = Mailer()

# Notify students about new NCERT content
mailer.send(
    to="student@example.com",
    template="ncert_update",
    data={
        "class": 10,
        "subject": "Mathematics",
        "chapter": "Trigonometry",
        "url": "https://abcsteps.com/ncert/class10/maths/trigonometry"
    }
)
```

---

## 🧪 Testing

```bash
# Run all tests
pytest tests/

# Run with coverage
pytest --cov=src tests/
```

---

## 📝 Development Workflow

```bash
# 1. Create feature branch
git checkout -b feature/your-feature

# 2. Make changes and test
python tests/test_mailer.py

# 3. Commit changes
git add .
git commit -m "feat: add your feature"

# 4. Push to GitHub
git push origin feature/your-feature

# 5. Create Pull Request
```

---

## 🙏 Philosophy

> *"कर्मण्येवाधिकारस्ते मा फलेषु कदाचन"*
> "You have the right to action alone, never to its fruits"

This project follows **Nishkaam Karma Yoga**:
- Selfless service to students
- Quality communication
- Ethical email practices (no spam)
- Transparent opt-in/opt-out

---

## 📄 License

MIT License - See LICENSE file for details

---

## 🤝 Contributing

Contributions welcome! Please read our guidelines before submitting PRs.

---

## 📞 Contact

- **Project Owner**: Surendra Singh Chouhan
- **Lead Developer**: Divyanshu Singh Chouhan
- **Repository**: https://github.com/MirchiBada/BOB-Mailer

---

**जय श्रीकृष्ण!** 🙏

*Last Updated: January 20, 2026*
*Version: 0.1.0 - Development*
