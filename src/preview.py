"""
BOB Mailer - Email Preview & Rendering
Break Ordinary Boundaries

Beautiful email preview and rendering system
"""

import re
import html
import json
from typing import Any
from dataclasses import dataclass
import logging
import webbrowser
import tempfile

logger = logging.getLogger(__name__)


# =============================================================================
# CSS Inliner
# =============================================================================

class CSSInliner:
    """
    Inline CSS for email compatibility

    Email clients have limited CSS support.
    This inlines styles for maximum compatibility.
    """

    # Common CSS properties that need inlining
    INLINE_SAFE = [
        'color', 'background', 'background-color', 'font-family', 'font-size',
        'font-weight', 'font-style', 'text-align', 'text-decoration', 'line-height',
        'padding', 'padding-top', 'padding-right', 'padding-bottom', 'padding-left',
        'margin', 'margin-top', 'margin-right', 'margin-bottom', 'margin-left',
        'border', 'border-radius', 'width', 'max-width', 'height', 'display'
    ]

    @classmethod
    def inline(cls, html_content: str, css: str = "") -> str:
        """
        Inline CSS into HTML

        Args:
            html_content: HTML content
            css: Additional CSS to inline

        Returns:
            HTML with inlined CSS
        """
        # Extract existing <style> blocks
        style_pattern = r'<style[^>]*>(.*?)</style>'
        styles = re.findall(style_pattern, html_content, re.DOTALL | re.IGNORECASE)

        all_css = css + "\n" + "\n".join(styles)

        # Parse CSS rules (simplified)
        rules = cls._parse_css(all_css)

        # Apply rules (simplified inline)
        for selector, properties in rules.items():
            # Build style string
            style_str = "; ".join(f"{k}: {v}" for k, v in properties.items())

            # Simple tag matching (e.g., "p", "h1", "div")
            if re.match(r'^[a-z]+$', selector):
                pattern = f'<{selector}([^>]*)>'

                def replace(m, *, selector=selector, style_str=style_str):
                    existing = m.group(1)
                    if 'style=' in existing:
                        # Append to existing style
                        existing = re.sub(
                            r'style="([^"]*)"',
                            lambda style_match: (
                                f'style="{style_match.group(1)}; {style_str}"'
                            ),
                            existing
                        )
                        return f'<{selector}{existing}>'
                    return f'<{selector}{existing} style="{style_str}">'

                html_content = re.sub(pattern, replace, html_content, flags=re.IGNORECASE)

        return html_content

    @classmethod
    def _parse_css(cls, css: str) -> dict[str, dict[str, str]]:
        """Parse CSS into rules dict"""
        rules = {}

        # Remove comments
        css = re.sub(r'/\*.*?\*/', '', css, flags=re.DOTALL)

        # Find rule blocks
        pattern = r'([^{]+)\{([^}]+)\}'
        matches = re.findall(pattern, css)

        for selector, properties in matches:
            selector = selector.strip()
            props = {}

            for prop in properties.split(';'):
                if ':' in prop:
                    key, value = prop.split(':', 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if key in cls.INLINE_SAFE:
                        props[key] = value

            if props:
                rules[selector] = props

        return rules


# =============================================================================
# Email Renderer
# =============================================================================

@dataclass
class RenderedEmail:
    """Rendered email result"""
    html: str
    text: str
    subject: str
    preview_url: str | None = None
    warnings: list[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "html": self.html,
            "text": self.text,
            "subject": self.subject,
            "preview_url": self.preview_url,
            "warnings": self.warnings or []
        }


class EmailRenderer:
    """
    BOB Mailer Email Renderer
    Break Ordinary Boundaries

    Renders emails with:
    - Template rendering
    - CSS inlining
    - HTML to text conversion
    - Mobile responsiveness
    - Dark mode support
    """

    # Base email wrapper template
    BASE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <!--[if mso]>
    <noscript>
        <xml>
            <o:OfficeDocumentSettings>
                <o:PixelsPerInch>96</o:PixelsPerInch>
            </o:OfficeDocumentSettings>
        </xml>
    </noscript>
    <![endif]-->
    <title>{subject}</title>
    <style>
        /* Reset */
        body, table, td, p, a, li {{ -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; }}
        table, td {{ mso-table-lspace: 0pt; mso-table-rspace: 0pt; }}
        img {{ -ms-interpolation-mode: bicubic; border: 0; height: auto; line-height: 100%; outline: none; text-decoration: none; }}
        body {{ margin: 0 !important; padding: 0 !important; width: 100% !important; }}

        /* Dark mode */
        @media (prefers-color-scheme: dark) {{
            .dark-mode-bg {{ background-color: #1a1a1a !important; }}
            .dark-mode-text {{ color: #ffffff !important; }}
            .dark-mode-secondary {{ color: #b0b0b0 !important; }}
        }}

        /* Mobile */
        @media screen and (max-width: 600px) {{
            .mobile-full {{ width: 100% !important; }}
            .mobile-padding {{ padding: 10px !important; }}
            .mobile-hide {{ display: none !important; }}
            .mobile-center {{ text-align: center !important; }}
        }}
    </style>
</head>
<body style="margin: 0; padding: 0; background-color: #f4f4f5;">
    <!-- Preview text -->
    <div style="display: none; max-height: 0; overflow: hidden;">
        {preview_text}
    </div>

    <!-- Email container -->
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #f4f4f5;">
        <tr>
            <td align="center" style="padding: 20px 10px;">
                <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" class="mobile-full" style="background-color: #ffffff; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.08);">
                    <tr>
                        <td style="padding: 40px 30px;" class="mobile-padding">
                            {content}
                        </td>
                    </tr>
                </table>

                <!-- Footer -->
                <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" class="mobile-full">
                    <tr>
                        <td style="padding: 20px 30px; text-align: center; color: #9ca3af; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 12px;">
                            {footer}
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""

    DEFAULT_FOOTER = """
        <p style="margin: 0;">Sent with BOB Mailer - Break Ordinary Boundaries</p>
        <p style="margin: 5px 0 0 0;">Philosophy: Nishkaam Karma Yoga - Selfless Service</p>
    """

    def __init__(self):
        self.inliner = CSSInliner()

    def render(
        self,
        html_content: str,
        subject: str,
        preview_text: str = "",
        use_wrapper: bool = True,
        inline_css: bool = True,
        footer: str = None
    ) -> RenderedEmail:
        """
        Render email for sending

        Args:
            html_content: HTML body content
            subject: Email subject
            preview_text: Preview text for email clients
            use_wrapper: Wrap with base template
            inline_css: Inline CSS styles
            footer: Custom footer HTML

        Returns:
            RenderedEmail with rendered content
        """
        warnings = []

        # Generate preview text from content if not provided
        if not preview_text:
            preview_text = self._extract_preview(html_content)

        # Apply wrapper template
        if use_wrapper:
            rendered_html = self.BASE_TEMPLATE.format(
                subject=html.escape(subject),
                preview_text=html.escape(preview_text),
                content=html_content,
                footer=footer or self.DEFAULT_FOOTER
            )
        else:
            rendered_html = html_content

        # Inline CSS
        if inline_css:
            rendered_html = self.inliner.inline(rendered_html)

        # Convert to plain text
        plain_text = self._html_to_text(rendered_html)

        # Validate
        validation_warnings = self._validate(rendered_html)
        warnings.extend(validation_warnings)

        return RenderedEmail(
            html=rendered_html,
            text=plain_text,
            subject=subject,
            warnings=warnings
        )

    def _extract_preview(self, html_content: str, max_length: int = 150) -> str:
        """Extract preview text from HTML"""
        # Strip tags
        text = re.sub(r'<[^>]+>', '', html_content)
        # Normalize whitespace
        text = ' '.join(text.split())
        # Truncate
        if len(text) > max_length:
            text = text[:max_length-3] + "..."
        return text

    def _html_to_text(self, html_content: str) -> str:
        """Convert HTML to plain text"""
        text = html_content

        # Remove style and script blocks
        text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)

        # Convert links
        text = re.sub(r'<a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>', r'\2 (\1)', text, flags=re.IGNORECASE)

        # Convert headers
        for i in range(1, 7):
            text = re.sub(f'<h{i}[^>]*>([^<]*)</h{i}>', r'\n\n\1\n' + '=' * (7-i) + '\n', text, flags=re.IGNORECASE)

        # Convert paragraphs and breaks
        text = re.sub(r'<br[^>]*>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'<p[^>]*>', '\n\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</p>', '', text, flags=re.IGNORECASE)

        # Convert lists
        text = re.sub(r'<li[^>]*>', '\n  * ', text, flags=re.IGNORECASE)
        text = re.sub(r'</li>', '', text, flags=re.IGNORECASE)

        # Remove remaining tags
        text = re.sub(r'<[^>]+>', '', text)

        # Decode entities
        text = html.unescape(text)

        # Clean up whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = text.strip()

        return text

    def _validate(self, html_content: str) -> list[str]:
        """Validate rendered email"""
        warnings = []

        # Check size
        size_kb = len(html_content.encode('utf-8')) / 1024
        if size_kb > 100:
            warnings.append(f"Email size ({size_kb:.1f}KB) exceeds recommended 100KB")

        # Check for common issues
        if 'javascript:' in html_content.lower():
            warnings.append("Contains JavaScript (will be blocked by most email clients)")

        if '<form' in html_content.lower():
            warnings.append("Contains form elements (not supported in most email clients)")

        # Check image count
        images = re.findall(r'<img[^>]+>', html_content, re.IGNORECASE)
        if len(images) > 20:
            warnings.append(f"Contains {len(images)} images (may affect load time)")

        return warnings


# =============================================================================
# Preview Server
# =============================================================================

class EmailPreview:
    """
    Email preview system

    Generates preview URLs for testing
    """

    def __init__(self):
        self.renderer = EmailRenderer()
        self._previews: dict[str, str] = {}

    def create_preview(
        self,
        html_content: str,
        subject: str,
        recipient: str = "preview@example.com",
        sender: str = "BOB Mailer <noreply@example.com>"
    ) -> str:
        """
        Create an email preview

        Args:
            html_content: HTML content
            subject: Email subject
            recipient: Preview recipient
            sender: Preview sender

        Returns:
            Preview ID
        """
        import uuid

        preview_id = str(uuid.uuid4())[:8]

        # Render the email
        rendered = self.renderer.render(
            html_content=html_content,
            subject=subject
        )

        # Create preview page
        preview_html = self._create_preview_page(
            rendered=rendered,
            recipient=recipient,
            sender=sender,
            preview_id=preview_id
        )

        self._previews[preview_id] = preview_html

        return preview_id

    def get_preview(self, preview_id: str) -> str | None:
        """Get preview HTML by ID"""
        return self._previews.get(preview_id)

    def open_in_browser(self, preview_id: str) -> bool:
        """Open preview in browser"""
        preview_html = self._previews.get(preview_id)
        if not preview_html:
            return False

        # Write to temp file
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.html',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(preview_html)
            temp_path = f.name

        # Open in browser
        webbrowser.open(f'file://{temp_path}')

        return True

    def save_preview(self, preview_id: str, path: str) -> bool:
        """Save preview to file"""
        preview_html = self._previews.get(preview_id)
        if not preview_html:
            return False

        with open(path, 'w', encoding='utf-8') as f:
            f.write(preview_html)

        return True

    def _create_preview_page(
        self,
        rendered: RenderedEmail,
        recipient: str,
        sender: str,
        preview_id: str
    ) -> str:
        """Create full preview page with controls"""
        return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Email Preview - {html.escape(rendered.subject)}</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            margin: 0;
            padding: 0;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #1e1e2e;
            color: #cdd6f4;
        }}
        .toolbar {{
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            background: #181825;
            padding: 12px 20px;
            display: flex;
            align-items: center;
            gap: 20px;
            border-bottom: 1px solid #313244;
            z-index: 1000;
        }}
        .toolbar h1 {{
            margin: 0;
            font-size: 16px;
            font-weight: 600;
            color: #cba6f7;
        }}
        .toolbar .meta {{
            font-size: 13px;
            color: #7f849c;
        }}
        .toolbar .meta strong {{
            color: #bac2de;
        }}
        .toolbar .actions {{
            margin-left: auto;
            display: flex;
            gap: 10px;
        }}
        .toolbar button {{
            background: #313244;
            border: none;
            padding: 8px 16px;
            border-radius: 6px;
            color: #cdd6f4;
            cursor: pointer;
            font-size: 13px;
        }}
        .toolbar button:hover {{
            background: #45475a;
        }}
        .toolbar button.active {{
            background: #cba6f7;
            color: #1e1e2e;
        }}
        .view-toggle {{
            display: flex;
            background: #313244;
            border-radius: 6px;
            overflow: hidden;
        }}
        .view-toggle button {{
            border-radius: 0;
        }}
        .container {{
            padding: 80px 20px 20px;
        }}
        .device-frame {{
            margin: 0 auto;
            background: #fff;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 25px 50px rgba(0,0,0,0.5);
            transition: all 0.3s;
        }}
        .device-frame.desktop {{
            max-width: 800px;
        }}
        .device-frame.tablet {{
            max-width: 768px;
        }}
        .device-frame.mobile {{
            max-width: 375px;
        }}
        .email-header {{
            background: #f8fafc;
            padding: 15px 20px;
            border-bottom: 1px solid #e2e8f0;
        }}
        .email-header .subject {{
            font-weight: 600;
            font-size: 16px;
            color: #1e293b;
            margin-bottom: 8px;
        }}
        .email-header .addresses {{
            font-size: 13px;
            color: #64748b;
        }}
        .email-body {{
            min-height: 400px;
        }}
        .email-body iframe {{
            width: 100%;
            height: 600px;
            border: none;
        }}
        .warnings {{
            margin-top: 20px;
            padding: 15px;
            background: #45475a;
            border-radius: 8px;
            max-width: 800px;
            margin-left: auto;
            margin-right: auto;
        }}
        .warnings h3 {{
            margin: 0 0 10px;
            color: #f9e2af;
            font-size: 14px;
        }}
        .warnings ul {{
            margin: 0;
            padding-left: 20px;
            color: #bac2de;
            font-size: 13px;
        }}
        .text-preview {{
            max-width: 800px;
            margin: 20px auto;
            padding: 20px;
            background: #181825;
            border-radius: 8px;
            font-family: 'Monaco', 'Menlo', monospace;
            font-size: 13px;
            white-space: pre-wrap;
            color: #a6e3a1;
            display: none;
        }}
        .text-preview.visible {{
            display: block;
        }}
    </style>
</head>
<body>
    <div class="toolbar">
        <h1>BOB Mailer Preview</h1>
        <div class="meta">
            <strong>From:</strong> {html.escape(sender)} &nbsp;|&nbsp;
            <strong>To:</strong> {html.escape(recipient)}
        </div>
        <div class="view-toggle">
            <button class="active" onclick="setDevice(event, 'desktop')">Desktop</button>
            <button onclick="setDevice(event, 'tablet')">Tablet</button>
            <button onclick="setDevice(event, 'mobile')">Mobile</button>
        </div>
        <div class="actions">
            <button onclick="toggleText()">Plain Text</button>
            <button onclick="downloadHtml()">Download HTML</button>
        </div>
    </div>

    <div class="container">
        <div class="device-frame desktop" id="device-frame">
            <div class="email-header">
                <div class="subject">{html.escape(rendered.subject)}</div>
                <div class="addresses">
                    From: {html.escape(sender)}<br>
                    To: {html.escape(recipient)}
                </div>
            </div>
            <div class="email-body">
                <iframe id="email-frame" sandbox="" srcdoc="{html.escape(rendered.html, quote=True)}"></iframe>
            </div>
        </div>

        <pre class="text-preview" id="text-preview">{html.escape(rendered.text)}</pre>

        {self._render_warnings(rendered.warnings)}
    </div>

    <script>
        const frame = document.getElementById('device-frame');
        const buttons = document.querySelectorAll('.view-toggle button');

        function setDevice(evt, device) {{
            frame.className = 'device-frame ' + device;
            buttons.forEach(b => b.classList.remove('active'));
            if (evt && evt.currentTarget) {{
                evt.currentTarget.classList.add('active');
            }}
        }}

        function toggleText() {{
            const preview = document.getElementById('text-preview');
            preview.classList.toggle('visible');
        }}

        function downloadHtml() {{
            const html = {json.dumps(rendered.html).replace("</", "<\\/").replace("<!--", "<\\!--")};
            const blob = new Blob([html], {{type: 'text/html'}});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'email-preview.html';
            a.click();
        }}
    </script>
</body>
</html>
"""

    def _render_warnings(self, warnings: list[str]) -> str:
        """Render warnings section"""
        if not warnings:
            return ""

        items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
        return f"""
        <div class="warnings">
            <h3>Warnings</h3>
            <ul>{items}</ul>
        </div>
        """


# =============================================================================
# Global Instances
# =============================================================================

_renderer: EmailRenderer | None = None
_preview: EmailPreview | None = None


def get_renderer() -> EmailRenderer:
    """Get global renderer instance"""
    global _renderer
    if _renderer is None:
        _renderer = EmailRenderer()
    return _renderer


def get_preview() -> EmailPreview:
    """Get global preview instance"""
    global _preview
    if _preview is None:
        _preview = EmailPreview()
    return _preview
