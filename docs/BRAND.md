# BOB Mailer Brand Guide

## Product Identity

```text
BOB Mailer
Break Ordinary Boundaries — Sovereign Transactional Email Runtime
```

**BOB** (*Break Ordinary Boundaries*) is the open-source production AI engineering product series created at [**AI Engineering School — ABCsteps.com**](https://abcsteps.com/) by **Divyanshu Singh Chouhan** ([@div197](https://github.com/div197)).

## Positioning

Short:

```text
BOB Mailer is a single-container, SQLite-backed transactional email runtime
with immutable templates, signed webhooks, RFC 8058 unsubscribe, OpenAPI 3.1,
and native MCP tools for developers and AI agents.
```

## Public Tone

Prefer:

- **Proof over hype**: separate *verified locally* from *live verified*, and never equate provider submission (`submitted`) with mailbox receipt (`delivered`).
- **Operational clarity**: show exact commands, exact exit codes, exact schema guarantees.
- **Sovereign simplicity**: one SQLite WAL container replacing brittle scripts or oversized Celery/Redis/RabbitMQ stacks.

Avoid:

- Claiming ZeptoMail, Zoho, Google, or Docker affiliation or endorsement.
- Using official third-party trademarks or icons in product diagrams.
- Overclaiming multi-node distributed clustering or SaaS CRM parity.

## Visual Direction

All README visual assets live in `docs/assets/` as `.webp` files sharing one cohesive editorial design language:

- **Canvas**: Crisp editorial white (`#FFFFFF`) with subtle slate blueprint grid (`#E2E8F0`) for sharp legibility across light and dark GitHub themes.
- **Surfaces**: Deep Obsidian Charcoal (`#0F172A`) for dark runtime/core cards and primary headlines.
- **Accents**: Royal Cobalt (`#2563EB`) for primary delivery flow, Verified Emerald (`#059669`) for health & verification proofs, Teal (`#0D9488`) for provider routing, and Warm Amber (`#D97706`) for governance/compliance signals.

### README Visual Assets

| Asset | Job |
|---|---|
| `docs/assets/bob-mailer-banner.webp` | First impression & product promise: Sovereign Transactional Email Runtime in one supervised SQLite container. |
| `docs/assets/bob-mailer-architecture.webp` | End-to-end 5-stage system architecture from Ingress & Guardrails through SQLite WAL v4 Core & Supervisor to Egress & Proof. |
| `docs/assets/bob-mailer-capabilities.webp` | 6-card capability map & delivery contract (`Submitted != Delivered`). |

## Recommended GitHub Repository Metadata

**Description:**

```text
BOB Mailer: Sovereign transactional email runtime in one SQLite-backed container — idempotent queue, immutable templates, signed webhooks, RFC 8058 unsubscribe, OpenAPI 3.1 & MCP server for developers and AI agents.
```

**Topics:**

```text
email
transactional-email
zeptomail
smtp
sqlite
openapi
mcp
model-context-protocol
ai-agents
rfc-8058
docker
python
bob-series
abcsteps
```
