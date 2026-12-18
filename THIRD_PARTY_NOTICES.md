# Third-Party Notices & Attributions

**BOB Mailer** (`div197/BOB-Mailer`) is licensed under the [MIT License](LICENSE). It builds on the Python 3.14 standard library (`sqlite3`, `http.server`, `smtplib`, `html.parser`, `hmac`, `email`) and a minimal set of pinned open-source dependencies.

## Runtime Dependencies

| Package | License | Purpose |
|---|---|---|
| [`pydantic`](https://github.com/pydantic/pydantic) | MIT | Strict configuration & `TemplateArtifact v1` schema validation |
| [`pydantic-settings`](https://github.com/pydantic/pydantic-settings) | MIT | Typed environment variable loading & alias normalization |
| [`python-dotenv`](https://github.com/theskumar/python-dotenv) | BSD-3-Clause | Local `.env` loading |
| [`requests`](https://github.com/psf/requests) | Apache-2.0 | ZeptoMail HTTP transport |
| [`urllib3`](https://github.com/urllib3/urllib3) | MIT | Pinned HTTP connection pool (`2.8.1`, 0 known CVEs) |
| [`jinja2`](https://github.com/pallets/jinja2) | BSD-3-Clause | Strict HTML/text template rendering |
| [`markdown`](https://github.com/Python-Markdown/markdown) | BSD-3-Clause | Markdown-to-HTML email rendering |
| [`structlog`](https://github.com/hynek/structlog) | MIT / Apache-2.0 | Structured operational logging |

## Development & Verification Tools

| Package / Container | License | Purpose |
|---|---|---|
| [`pytest`](https://github.com/pytest-dev/pytest) | MIT | Automated contract & regression test suite |
| [`hypothesis`](https://github.com/HypothesisWorks/hypothesis) | MPL-2.0 | Property-based testing |
| [`ruff`](https://github.com/astral-sh/ruff) | MIT | Fast Python linting |
| [`pip-audit`](https://github.com/pypa/pip-audit) | Apache-2.0 | Local vulnerability auditing |
| [`Mailpit`](https://github.com/axllent/mailpit) *(dev compose only)* | MIT | Offline local SMTP capture sink (`docker-compose.dev.yml`) |

## Trademark Notice

BOB Mailer is independent open-source software created at **AI Engineering School — ABCsteps.com**. It is not affiliated with, endorsed by, or sponsored by Zoho Corporation (ZeptoMail), Google LLC, Docker Inc., or Anthropic PBC. All product names and trademarks belong to their respective owners and are used strictly nominatively.
