# BOB Mailer v3.0 Architecture Research

Status: design baseline for v3.0.0 (August 2026)

This document records the evidence and decisions behind the v3 transformation. It is intentionally explicit about what is adopted, what is only a reference, and what remains an operational gate.

## Product boundary

BOB Mailer is an application email system, not an email mailbox, an SMTP replacement, or a general marketing-automation suite. Its core responsibility is to accept a validated message, persist intent, deliver through a provider, ingest provider events, and expose a truthful state machine to both agents and humans.

The v3 boundary is:

1. provider-neutral message and event contracts;
2. secure, authenticated API and signed webhook ingress;
3. durable local queue with atomic worker leases and retry safety;
4. campaign and template primitives built on the same delivery state machine;
5. deterministic, machine-readable health, audit, and failure reporting;
6. an adapter seam for additional providers without coupling domain code to one vendor.

The system must not claim that an email was delivered merely because it was accepted locally or submitted to a provider. The states remain distinct: accepted, queued, processing, submitted, delivered, opened, clicked, bounced, complained, suppressed, failed, and cancelled.

## Runtime decision

Python 3.14.6 is the current stable maintenance release as of 2026-08-14. Python 3.15 is listed as a prerelease, so it is not the production target for v3. The repository should declare Python `>=3.14,<3.15`, test on 3.14, and upgrade to 3.15 only after its final release and dependency compatibility are proven.

Python 3.14 also makes the old naive-UTC pattern unacceptable for new code. v3 uses timezone-aware UTC values through `src/time_utils.py`; legacy database timestamps are interpreted as UTC during migration.

Primary runtime evidence:

- https://www.python.org/downloads/release/python-3140/
- https://www.python.org/downloads/
- https://docs.python.org/3.14/library/datetime.html

## First-principles invariants

### Delivery

- A queue claim is atomic and has an owner plus expiry.
- A worker may retry transport failures, but the domain is at-least-once unless the provider supports an idempotency key.
- Every send attempt has a stable client reference. Retries must reuse it.
- Provider responses are evidence of submission, not proof of delivery.
- A webhook is accepted only after authentication, freshness, schema parsing, and idempotent receipt recording.

### Security

- The provider key and BOB API token are secrets and never appear in logs, previews, tests, docs, or error payloads.
- API authentication is closed by default; only liveness, readiness, and version probes are intentionally public.
- CORS is an allowlist, never a wildcard in a remotely reachable deployment.
- Request and webhook bodies have explicit byte limits.
- Template paths, SQL identifiers, recipient lists, and event names are allowlisted rather than interpolated from input.

### Truthfulness

- Readiness reports a failed dependency as not ready; it never converts an exception into a green result.
- Provider reachability is not inferred from a configured key or DNS resolution.
- Campaign totals count terminal delivery outcomes, not merely queued records.
- A suppressed recipient is not reported as successfully sent.
- A release is “live verified” only after a separate credentialed provider smoke and webhook round trip.

### Agent-first operation

- Every API response has stable JSON keys and a request/correlation identifier.
- Errors identify the field and recovery class without leaking internal exceptions.
- Health and metrics are machine-readable before they are human-readable.
- State transitions are explicit and auditable; agents can resume from durable state instead of inferring intent from logs.

## Ecosystem assessment

### Adopt now

| Tool or project | Strength | v3 decision |
|---|---|---|
| [uv](https://github.com/astral-sh/uv) | Fast project/dependency manager, Python installer, universal lockfile, reproducible commands | Adopt for development, CI, lockfile, and Python 3.14 management. It is tooling, not a runtime dependency. |
| [Ruff](https://github.com/astral-sh/ruff) | Fast linting and formatting in one tool | Adopt with a focused configuration; use it to expose unsafe imports, complexity, and stale code without mass-formatting the whole historical tree blindly. |
| [pytest](https://github.com/pytest-dev/pytest) | Scales from focused tests to integration suites and supports existing unittest-style tests | Adopt as the canonical runner while keeping the legacy script as a compatibility smoke. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Finds edge cases through property-based input generation and shrinking | Included in the dev extra; add property-based cases as the validation corpus grows. |
| [pip-audit](https://github.com/pypa/pip-audit) | Audits dependency trees against packaging advisories and can emit machine-readable output | Add to CI and release checks. It complements, but does not replace, code review or secret scanning. |

### Reference, not an immediate dependency

| Project | What it teaches | Why it is not pulled into the core now |
|---|---|---|
| [Celery](https://github.com/celery/celery) | Proven broker-backed distributed task execution and multiple worker transports | It requires an operational broker and changes the deployment model. Keep a queue-provider seam; adopt only when SQLite/local durability is a measured bottleneck. |
| [Temporal Python SDK](https://github.com/temporalio/sdk-python) | Durable, replayable long-running workflows and versioned workers | Excellent for multi-day orchestration, but a major control-plane commitment for a mailer whose immediate need is a correct delivery queue. Re-evaluate for scheduled multi-step journeys, not basic sends. |
| [Prometheus client](https://github.com/prometheus/client_python) | Standard metrics exposition and instrumentation | Prefer the current dependency-light health surface first; add once metric names and cardinality are designed. |
| [OpenTelemetry Python](https://github.com/open-telemetry/opentelemetry-python) | Cross-service traces, metrics, and context propagation | Add behind an optional observability extra after request IDs and audit events are stable. |

## Competitive and adjacent systems

| System | Primary strength | Lesson for BOB Mailer | Boundary |
|---|---|---|---|
| ZeptoMail | Transactional API and provider webhooks | Implement the exact `zoho-enczapikey` transport contract and `producer-signature` verification; preserve provider-neutral domain events | Current first provider; live verification still requires configured credentials |
| Resend | Developer experience and request idempotency keys | Stable idempotency keys make safe retries explicit; v3 keeps this concept even when ZeptoMail does not provide the same API feature | Direct provider alternative, not an internal dependency |
| Postmark | Strong transactional separation through Message Streams and detailed event webhooks | Separate transactional and broadcast intent in the domain and keep event transitions typed | Direct provider alternative |
| Amazon SES | Scale, configurable event publishing, and AWS integration | Provider events need an explicit configuration and destination; do not confuse send acceptance with delivery | Direct provider alternative with higher infrastructure responsibility |
| Mailgun | Developer-focused delivery tooling, logs, webhooks, routing, and validation | Provider adapters should allow richer diagnostics and inbound capabilities without polluting the core contract | Direct provider alternative |
| listmonk | High-performance self-hosted campaigns, lists, and segmentation | Campaign UX and list primitives are a useful reference; preserve BOB’s simpler local-first scope and license compatibility | Adjacent campaign product, not a dependency |
| Novu | Multi-channel notification workflows and provider abstraction | A future workflow layer should use explicit channels and preferences | Adjacent notification platform; its open-core licensing means no code adoption without review |
| Mautic | Broad open-source marketing automation | Confirms the size of the marketing-automation problem; do not silently turn BOB Mailer into a CRM/MA suite | Adjacent product |
| Hyvor Relay / Postal-style systems | Self-hosted provider infrastructure | Useful reference for provider operations and queueing | Not required while BOB Mailer delegates delivery to ZeptoMail |

Sources: [ZeptoMail API](https://www.zoho.com/zeptomail/help/api/email-sending.html), [ZeptoMail webhooks](https://www.zoho.com/zeptomail/help/webhooks.html), [Resend idempotency](https://resend.com/docs/dashboard/emails/idempotency-keys), [Postmark developer documentation](https://postmarkapp.com/developer/), [Amazon SES event publishing](https://docs.aws.amazon.com/ses/latest/dg/event-publishing-create-configuration-set.html), [Mailgun comparison material](https://www.mailgun.com/compare/), [listmonk](https://github.com/knadh/listmonk), [Novu](https://github.com/novuhq/novu), [Mautic](https://github.com/mautic/mautic), [Hyvor Relay](https://github.com/hyvor/relay).

## Ambiguous competitor names

The phrases “Invoke 0” and “Email 0” do not identify a single direct email-delivery competitor in the available evidence. Search results identify [Invoke](https://github.com/invoke-ai/InvokeAI) as a creative-media application, [Invoke](https://github.com/pyinvoke/invoke) as a Python task-execution library, and [0.email](https://0.email/) as an email client category rather than a transactional sending API. They should not drive architecture decisions unless the exact product or URL is supplied.

## v3 implementation order

1. **Completed locally:** provider-safe state machine, signed webhooks, receipt deduplication, status transitions, and campaign consistency.
2. **Completed locally:** API authentication, body limits, allowlisted CORS, safe error envelopes, and threaded local serving.
3. **Completed locally:** request IDs, stable error codes, version endpoint, readiness semantics, and machine-readable responses.
4. **Completed locally:** `pyproject.toml`, Python 3.14 declaration, uv lock workflow, Ruff, pytest, Hypothesis dev extra, and pip-audit check.
5. **Pending:** add further provider adapters only after the ZeptoMail path is verified with fake transport tests; then consider Resend/Postmark/SES behind the same interface.
6. **Pending operational gate:** publish the reviewed branch, then separately perform credentialed provider sends, public webhook round trips, and supervised deployment checks.
