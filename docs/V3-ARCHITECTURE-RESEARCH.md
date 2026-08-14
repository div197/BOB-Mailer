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
| [uv](https://github.com/astral-sh/uv) | Fast project/dependency manager, Python installer, universal lockfile, reproducible commands | Adopt for local development, release checks, lockfile, and Python 3.14 management. It is tooling, not a runtime dependency. |
| [Ruff](https://github.com/astral-sh/ruff) | Fast linting and formatting in one tool | Adopt with a focused configuration; use it to expose unsafe imports, complexity, and stale code without mass-formatting the whole historical tree blindly. |
| [pytest](https://github.com/pytest-dev/pytest) | Scales from focused tests to integration suites and supports existing unittest-style tests | Adopt as the canonical runner while keeping the legacy script as a compatibility smoke. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Finds edge cases through property-based input generation and shrinking | Included in the dev extra; add property-based cases as the validation corpus grows. |
| [pip-audit](https://github.com/pypa/pip-audit) | Audits dependency trees against packaging advisories and can emit machine-readable output | Run as a local release check. It complements, but does not replace, code review or secret scanning. |

### Reference, not an immediate dependency

| Project | What it teaches | Why it is not pulled into the core now |
|---|---|---|
| [Celery](https://github.com/celery/celery) | Proven broker-backed distributed task execution and multiple worker transports | It requires an operational broker and changes the deployment model. Keep a queue-provider seam; adopt only when SQLite/local durability is a measured bottleneck. |
| [Temporal Python SDK](https://github.com/temporalio/sdk-python) | Durable, replayable long-running workflows and versioned workers | Excellent for multi-day orchestration, but a major control-plane commitment for a mailer whose immediate need is a correct delivery queue. Re-evaluate for scheduled multi-step journeys, not basic sends. |
| [Prometheus client](https://github.com/prometheus/client_python) | Standard metrics exposition and instrumentation | Prefer the current dependency-light health surface first; add once metric names and cardinality are designed. |
| [OpenTelemetry Python](https://github.com/open-telemetry/opentelemetry-python) | Cross-service traces, metrics, and context propagation | Add behind an optional observability extra after request IDs and audit events are stable. |

### Dependency review — checked 2026-08-14

The direct runtime and development pins were compared with the current PyPI
package metadata for [python-dotenv](https://pypi.org/project/python-dotenv/),
[Pydantic](https://pypi.org/project/pydantic/),
[pydantic-settings](https://pypi.org/project/pydantic-settings/),
[Requests](https://pypi.org/project/requests/),
[urllib3](https://pypi.org/project/urllib3/),
[Jinja2](https://pypi.org/project/Jinja2/),
[Markdown](https://pypi.org/project/Markdown/),
[structlog](https://pypi.org/project/structlog/),
[pytest](https://pypi.org/project/pytest/),
[Hypothesis](https://pypi.org/project/hypothesis/),
[Ruff](https://pypi.org/project/ruff/), and
[pip-audit](https://pypi.org/project/pip-audit/). Every direct pin already
matches the current index version. `uv lock --dry-run --upgrade` reports no
lockfile changes; the apparent `pydantic-core` outdated result is an indirect
package constrained by the exact Pydantic pin, and its targeted dry-run also
reports no changes. No dependency upgrade or new dependency is justified in
this episode. `pip-audit` reports no known vulnerabilities.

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

## Emailcn decision

Checked at: 2026-08-14. The referenced repository is [shadcn-labs/emailcn](https://github.com/shadcn-labs/emailcn).

Emailcn is a strong reference for the authoring side of BOB Mailer. Its README
describes free, reusable components for React Email, MJML React, and JSX Email;
its package is a private Next.js application; and its registry exposes
theme-aware components through a shadcn-compatible format. The repository is
MIT-licensed. These facts are directly useful, but they do not make Emailcn a
drop-in Python library or a delivery provider.

| Emailcn strength | BOB Mailer use | Boundary we preserve |
|---|---|---|
| Component registry and composable email blocks | Build a reusable, agent-discoverable template catalog | The delivery core consumes an approved compiled artifact, not arbitrary JSX or a remote registry at send time |
| Theme tokens and multiple visual systems | Give templates explicit theme/version metadata and deterministic previews | Themes must pass BOB’s accessibility, size, URL, unsubscribe, and client-compatibility checks |
| React Email, MJML React, and JSX Email bases | Keep renderer choice in the authoring contract | One canonical compiled HTML/text artifact is submitted to the queue; renderer disagreement is never resolved during a live send |
| shadcn registry ergonomics | Let agents add a known component by name and revision | Registry installation is a build-time action with a pinned source revision and license record |

### Decision: adopt the ideas and selected MIT-licensed assets, not the application wholesale

The current BOB Mailer repository is a Python delivery system with a durable
SQLite queue, provider adapters, signed webhook ingress, and a small built-in
Markdown/Jinja renderer. Importing Emailcn’s Next.js runtime into `src/` would
cross language, deployment, and trust boundaries without improving queue or
provider correctness. It would also turn three possible renderers into three
possible output semantics.

The chosen architecture is an optional authoring plane connected by a stable
template-artifact contract:

```text
Emailcn-compatible authoring plane
  source + theme + declared variables
             │ build/publish only
             ▼
deterministic Template Artifact v1
  subject + preview + HTML + text + metadata + content hash
             │ authenticated API / local import
             ▼
BOB Mailer Python core
  validate → persist → lease → provider submit → webhook evidence
```

React Email is the first authoring target because it is Emailcn’s default base
and maps cleanly to component-oriented templates. MJML React is a later
compatibility option when a measured client matrix justifies it. JSX Email is
not added merely because it exists; it must earn inclusion through a concrete
template or renderer requirement. At no point may the production send path
fetch Emailcn, execute untrusted authoring code, or depend on a remote registry.

If Emailcn source is copied rather than referenced, the future change must
pin a commit, preserve the MIT notice, record the exact files and dependencies,
and pass a license/dependency audit. The first integration slice should prefer
the contract and a small, reviewed component subset over a bulk vendor copy.

## Nishkaam engineering plan after the v3.0 foundation

The v3.0 merge is a source-control milestone, not proof of a live production
system. The following sequence is the smallest complete route from the proven
local foundation to a genuinely agent-first email platform. Each phase has an
exit gate; a later phase must not hide a failed earlier gate.

### Phase 0 — release the proven foundation

- Merge the reviewed v3.0 branch to `main` and keep the branch history intact.
- Keep GitHub Actions and `.github/workflows` intentionally absent. The
  repository’s release proof is the local, reproducible gate suite: tests,
  Ruff, compile, lock consistency, audit, and a manual secret review.
- Tag the exact v3.0 commit only after the main-branch local gates reproduce.
- Record live provider send, verified sender domain, DNS, public webhook, and
  deployment as separate amber operational gates.

Exit gate: a clean main checkout reproduces the same test and audit evidence;
no credential is present in the repository, logs, fixtures, or artifacts.

### Webhook POC checkpoint — checked 2026-08-14

The local webhook receiver has now been hardened for ZeptoMail's documented
URL-decoded `data=` form body, including `+` space encoding. The API-level
test proves signed delivery admission, nested payload normalization, replay
deduplication, and invalid-signature rejection. This is still local proof.
The public URL, ZeptoMail dashboard registration, and live provider webhook
round trip remain operational gates. The current synchronous callback path
also claims the receipt before callback execution and has no durable retry
outbox; business-critical webhook processing therefore remains a later
reliability phase. See
[`docs/WEBHOOK-OPERATIONS.md`](WEBHOOK-OPERATIONS.md) for the runbook.

### Phase 1 — Template Artifact v1 (implemented locally)

`src/template_artifacts.py` now provides the small, versioned contract before
any JavaScript workspace is added. It contains an immutable `artifact_id` and
`revision`, source and renderer metadata, subject and preview-text templates,
compiled HTML and text, declared personalization variables with types/default
policy, legal-footer and unsubscribe requirements, creation time, and a
SHA-256 content hash. `src/database.py` and `src/queue.py` persist and validate
the all-or-none artifact reference on every queued job, while `src/api.py`
returns that provenance to an agent. The repository guard and SQLite trigger
prevent a queued job's artifact identity or hash from being rewritten during
later lifecycle updates.

Required invariants:

- the content hash is canonical and independent of artifact identity, revision,
  map ordering, and creation timestamp;
- declared variables are the only variables that may reach rendering;
- HTML and plain text are already compiled and sanitized before the artifact
  can be accepted;
- a send references an immutable revision, never a mutable template name;
- a failed or superseded publication cannot become sendable by accident.

The local exit gate for this implementation is: schema,
deterministic-build, malicious-content, tamper, migration, repository, and
queue-reference tests.
The authoring bridge, publication registry, renderer parity, URL/alt-text
preflight, and live provider smoke remain later gates; this contract does not
claim that those capabilities already exist.

### Phase 2 — build the isolated authoring bridge

Create an isolated authoring workspace or companion deployment; do not turn the
Python delivery package into a Next.js runtime. Pin the selected Emailcn
snapshot and renderer dependencies. Provide a build command that emits the
Template Artifact v1 contract and a preview command that never has access to
provider credentials.

The first component slice should be deliberately small: layout, typography,
text, link/button, image with alt text, divider, and legal footer. Add theme
tokens and ecommerce/marketing blocks only after the base slice passes the
artifact and client-compatibility gates. The registry is an authoring input,
not a production runtime dependency.

Exit gate: a clean build works offline from the pinned lockfile, produces HTML
and text without network fetches, preserves third-party notices, and imports
the artifact into BOB Mailer without bypassing existing sanitization.

### Phase 3 — agent-first template lifecycle

Expose draft, validate, preview, publish, supersede, and rollback operations
with machine-readable responses and request IDs. Agents must be able to ask
which variables are required, which revisions are publishable, why validation
failed, and which immutable revision a campaign uses. Humans review the same
state; they do not need to reconstruct it from logs.

Exit gate: restart/replay tests prove that an interrupted agent can resume from
durable state, and an old campaign cannot silently change when a new revision
is published.

### Phase 4 — deliverability and compliance preflight

Add deterministic preflight checks for recipient/header injection, HTML safety,
plain-text parity, preview text, link schemes, image alt text, message size,
unsubscribe requirements for eligible traffic, and provider-specific limits.
Return structured errors and warnings. Never silently rewrite a published
artifact during queue processing.

Exit gate: fixture corpus covers valid, malformed, hostile, oversized, and
legacy templates; every rejection has a stable code and recovery action.

### Phase 5 — provider capability expansion

Keep ZeptoMail as the first adapter and add Resend, Postmark, or SES only when a
real requirement and current contract evidence exist. Model capabilities rather
than lowest-common-denominator guesses: idempotency, batch limits, tags,
streams/configuration sets, webhook signatures, suppression semantics, and
retry-after behavior. Reuse one provider-neutral domain event model.

Exit gate: each adapter passes the same fake-transport contract suite, records
submission separately from delivery, and documents the provider-specific live
smoke required for release.

### Phase 6 — operations, evidence, and scale

Add optional OpenTelemetry/Prometheus integrations only after metric names,
cardinality, request IDs, retention, and PII policy are stable. Measure SQLite
contention, queue latency, retry volume, webhook lag, and campaign volume
before considering a broker, Celery, Temporal, or a hosted database. Scale is a
response to measured pressure, not a badge of completeness.

Exit gate: load/recovery tests, backup/restore proof, retention verification,
dependency/SBOM/secret scans, and a supervised public deployment rehearsal all
pass with the evidence retained.

### Definition of complete v3

BOB Mailer v3 is complete only when the local engineering gates and the
credentialed operational gates are both green: deterministic template artifacts
are immutable and safe, an agent can operate the full lifecycle from durable
state, provider submission and delivery events remain distinct, retries are
bounded and auditable, public webhooks are authenticated and replay-safe, and
the deployed service has been tested end to end. Main-branch merge alone is
not that claim.

## v3 implementation order

1. **Completed locally:** provider-safe state machine, signed webhooks, receipt deduplication, status transitions, and campaign consistency.
2. **Completed locally:** API authentication, body limits, allowlisted CORS, safe error envelopes, and threaded local serving.
3. **Completed locally:** request IDs, stable error codes, version endpoint, readiness semantics, and machine-readable responses.
4. **Completed locally:** `pyproject.toml`, Python 3.14 declaration, uv lock workflow, Ruff, pytest, Hypothesis dev extra, and local pip-audit check.
5. **Pending:** add further provider adapters only after the ZeptoMail path is verified with fake transport tests; then consider Resend/Postmark/SES behind the same interface.
6. **Pending operational gate:** separately perform credentialed provider sends, public webhook round trips, and supervised deployment checks.
