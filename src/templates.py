"""
Template Manager for BOB Mailer

Handles email templates with Markdown → HTML conversion
"""

import os
from pathlib import Path
from typing import Dict, Any
import markdown
from jinja2 import Template

# Optional CSS inlining (for email compatibility)
try:
    from premailer import transform
except ImportError:
    transform = None


class TemplateManager:
    """Manages email templates"""

    def __init__(self, template_dir: str = None, auto_create_defaults: bool = True):
        """
        Initialize template manager

        Args:
            template_dir: Path to templates directory
            auto_create_defaults: Auto-create default templates if missing
        """
        if template_dir is None:
            template_dir = Path(__file__).parent.parent / "templates"
        self.template_dir = Path(template_dir)
        self.template_dir.mkdir(parents=True, exist_ok=True)

        # Auto-create default templates if directory is empty
        if auto_create_defaults:
            self._ensure_default_templates()

    def render(
        self,
        template_name: str,
        data: Dict[str, Any],
        format: str = "html"
    ) -> str:
        """
        Render template with data

        Args:
            template_name: Name of template file (without extension)
            data: Data to render in template
            format: Output format (html or text)

        Returns:
            Rendered content
        """
        template_path = self.template_dir / f"{template_name}.md"

        if not template_path.exists():
            raise FileNotFoundError(f"Template not found: {template_path}")

        # Read template
        content = template_path.read_text()

        # Render with Jinja2
        template = Template(content)
        rendered = template.render(**data)

        # Convert to HTML if needed
        if format == "html":
            rendered = markdown.markdown(rendered)
            # Inline CSS for email compatibility (if premailer available)
            if transform:
                rendered = transform(rendered)

        return rendered

    def create_template(self, name: str, content: str):
        """
        Create a new template

        Args:
            name: Template name
            content: Template content (Markdown)
        """
        template_path = self.template_dir / f"{name}.md"
        template_path.write_text(content)

    def list_templates(self) -> list[str]:
        """List all available templates"""
        return [
            f.stem for f in self.template_dir.glob("*.md")
            if not f.name.startswith("_")
        ]

    def _ensure_default_templates(self):
        """Create default templates if they don't exist"""
        for name, content in DEFAULT_TEMPLATES.items():
            template_path = self.template_dir / f"{name}.md"
            if not template_path.exists():
                template_path.write_text(content)

        # Also create a basic welcome template
        welcome_path = self.template_dir / "welcome.md"
        if not welcome_path.exists():
            welcome_path.write_text("""# Welcome to {{app_name}}!

Dear {{name}},

Thank you for joining us. We're excited to have you!

## Getting Started

Here are a few things you can do:

1. Explore the features
2. Check out the documentation
3. Contact support if you need help

Best regards,
The {{app_name}} Team

---

*You received this email because you signed up for {{app_name}}.*
""")

        # Create a simple notification template
        notification_path = self.template_dir / "notification.md"
        if not notification_path.exists():
            notification_path.write_text("""# {{title}}

Dear {{name}},

{{message}}

{{#if action_url}}
[{{action_text}}]({{action_url}})
{{/if action_url}}

---

*Sent by BOB Mailer*
""")


# Predefined templates
DEFAULT_TEMPLATES = {
    "ncert_update": """# 📚 New NCERT Content Available

Dear {{student_name}},

## New Chapter Added: {{chapter_name}}

**Class:** {{class}}
**Subject:** {{subject}}
**Chapter:** {{chapter_name}}

### What's New?

We've added comprehensive study material for this chapter including:

- Detailed notes
- Practice questions
- Previous year questions
- Important formulas

### Start Learning

[Access Now]({{chapter_url}})

---

*This notification was sent because you subscribed to NCERT updates for Class {{class}}.*

**To unsubscribe**, visit your [settings page]({{unsubscribe_url}}).
""",

    "exam_notification": """# 📢 Exam Notification: {{exam_name}}

Dear {{student_name}},

## {{notification_type}}

**Exam:** {{exam_name}}
{{#if important_date}}
**Important Date:** {{important_date}}
{{/if important_date}}

### Details

{{details}}

### Action Required

{{action_required}}

### Learn More

[View Full Notification]({{notification_url}})

---

*Stay updated with ABC Steps*

**Unsubscribe:** {{unsubscribe_url}}
""",

    "daily_current_affairs": """# 📰 Daily Current Affairs - {{date}}

Dear {{student_name}},

## Today's Highlights

### {{headline_1}}
{{summary_1}}

### {{headline_2}}
{{summary_2}}

### {{headline_3}}
{{summary_3}}

## Read Full Coverage

[Visit ABC Steps]({{daily_url}})

---

*Receive daily current affairs in your inbox*

**Manage preferences:** {{settings_url}}
""",
}
