# 🚀 BOB Mailer - Complete Setup Guide

## Step-by-Step Installation & Testing

### 1. Initial Setup

```bash
cd /home/dev/temp-repos/bob-mailer

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your credentials
nano .env
```

### 3. Run Tests

```bash
# Test 1: Configuration Test
python -c "from src.config import settings; print(f'Email: {settings.zepomail_from_email}')"

# Test 2: Import Test
python -c "from src.sender import ZeptoMailer; print('Import successful')"

# Test 3: Email Sending Test
python -m src.sender
```

### 4. Verify Setup

```bash
# Check Python version
python --version

# Check installed packages
pip list

# Check project structure
ls -la src/
```

---

## Quick Test Command

```bash
# One-line test
cd /home/dev/temp-repos/bob-mailer && source venv/bin/activate && python -m src.sender
```

---

## Troubleshooting

### Issue: Module not found
**Solution**: Ensure virtual environment is activated
```bash
source venv/bin/activate
```

### Issue: API Token invalid
**Solution**: Regenerate token in ZeptoMail dashboard
1. Go to ZeptoMail → Mail Agents
2. Click Setup Info (gear icon)
3. Generate new Send Mail Token
4. Update in .env file

---

**जय श्री कृष्ण!** 🙏
