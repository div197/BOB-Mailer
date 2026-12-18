# Security Policy

## Supported Versions

The active `v3.0.x` (*Stithaprajna*) release line receives security fixes and supply-chain updates. Older `v1.x` and `v2.x` lines are unmaintained.

| Version | Supported |
|---|---|
| `3.0.x` | Yes |
| `< 3.0` | No |

## Reporting a Vulnerability

**Never** post live API keys, ZeptoMail Send Mail Tokens, webhook secrets, database extracts, recipient email lists, or private transcripts in public GitHub issues or pull requests.

To report a security issue privately:

1. Use **GitHub Private Vulnerability Reporting** (*Security → Advisories → Report a vulnerability*) on [`div197/BOB-Mailer`](https://github.com/div197/BOB-Mailer), or contact the maintainer (`@div197`) privately.
2. Include a minimal synthetic reproduction, affected component/route, and estimated impact.
3. Expect initial acknowledgement within 72 hours.

## Security Model & Controls

BOB Mailer enforces defense-in-depth by default:

1. **Closed Authentication & Loopback Default**: `API_HOST` defaults to `127.0.0.1` and `API_AUTH_REQUIRED=True`. Operational endpoints reject requests with `401`/`503` unless a configured Bearer/`X-API-Key` token matches via `hmac.compare_digest`.
2. **Secret Redaction & Fail-Fast Boot**: All secret fields in `src/config.py` use `repr=False`. `BOBSupervisor` refuses to boot with placeholder secrets (`your_...`, `replace-with-...`) when auth or webhooks are enabled.
3. **HTML Sanitization & Sandboxed Preview**: `src/sanitize.py` parses HTML through stdlib `HTMLParser` to strip active tags, `on*` handlers, and obfuscated `javascript:`/`vbscript:`/`data:` URIs. `src/preview.py` renders email HTML inside `<iframe sandbox="">` with escaped inline JSON.
4. **Signed Webhook Ingress & Durable Outbox**: ZeptoMail callbacks require HMAC-SHA256 `producer-signature` validation plus timestamp TTL checks (`WEBHOOK_ALLOW_LEGACY_SIGNATURE=False` by default). Verified receipts are deduplicated atomically alongside durable outbox persistence.
5. **RFC 8058 Stateless One-Click Unsubscribe**: Public `POST /api/unsubscribe/{token}` requires `List-Unsubscribe=One-Click` and a valid HMAC-SHA256 signed token with bounded TTL.
6. **Immutable Template Provenance**: `TemplateArtifact v1` canonical SHA-256 digests and `template_artifacts` rows are locked at both Python and SQLite `BEFORE UPDATE` trigger layers.
7. **Supply-Chain Hygiene**: Dependencies are pinned in `uv.lock` and verified locally with `pip-audit` (`0` known CVEs).

See [docs/SECURITY-THREAT-MODEL.md](docs/SECURITY-THREAT-MODEL.md) for the full STRIDE threat matrix and residual risk boundaries.
