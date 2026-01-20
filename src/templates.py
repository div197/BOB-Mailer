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

    def __init__(self, template_dir: str = None):
        """
        Initialize template manager

        Args:
            template_dir: Path to templates directory
        """
        if template_dir is None:
            template_dir = Path(__file__).parent.parent / "templates"
        self.template_dir = Path(template_dir)
        self.template_dir.mkdir(parents=True, exist_ok=True)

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
