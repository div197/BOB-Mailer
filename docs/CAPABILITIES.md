# BOB Mailer v3.0.0 — Capability and Evidence Ledger

This document distinguishes local engineering proof from live operational
proof. “Implemented” means the code path exists; “verified” means the v3 test
suite exercises the relevant invariant. Neither label means a real provider
email was delivered.

## Verified local contracts

| Area | Evidence in v3 |
|---|---|
| Runtime | Python `>=3.14,<3.15`, exact `uv.lock`, compile check |
| Configuration | Pydantic settings, hidden secret repr, canonical `ZEPTOMAIL_*` names, legacy typo aliases |
| Queue | SQLite WAL/FK, migration-safe schema, atomic claims, worker leases, stale recovery |
| Retry semantics | Application-owned retry loop; transport POST retries disabled to avoid duplicate submission layers |
| Rate limits | Atomic second/minute/hour/day windows; health uses a non-consuming peek |
| Validation | Recipient, subject, content, attachment, control-character, and partial-list rejection |
| Templates | Strict missing-variable behavior, optional-field defaults, simple-name path boundary, sanitized HTML |
| API | Loopback default, token-gated operational routes, request IDs, body limit, safe JSON errors, CORS allowlist |
| Webhooks | ZeptoMail producer signature, timestamp TTL, HMAC-SHA256, nested event normalization, receipt deduplication |
| Campaigns | Variant persistence, normalized recipients, allowlisted status transitions, monotonic totals, pause/resume/cancel boundaries |
| Worker | Leased claims, suppression checks, provider result accounting, signal-safe background startup |
| Provider seam | `EmailProvider` protocol and registry; ZeptoMail adapter is the current implementation |
| Test quality | Compatibility smoke suite plus focused v3 contract/security suite |

## Implemented but operationally gated

These paths are present and locally testable, but require controlled external
verification before a release claim:

- ZeptoMail live API authentication and one approved test recipient.
- Verified sender address/domain and correct regional endpoint.
- Real provider response/request ID capture without exposing the token.
- Public webhook URL, TLS, provider secret, timestamp freshness, and replay
  behavior through the deployed ingress.
- DNS, SPF/DKIM/DMARC, provider quota, bounce/complaint behavior, and alerting.
- Long-running worker/scheduler supervision, restart policy, backups, and
  retention on the target host.

## Explicitly not claimed in v3

- Exactly-once external delivery. Local queue claims are atomic, but provider
  POSTs are an external side effect.
- Multi-provider production parity. The registry is ready for adapters; only
  ZeptoMail is implemented and should be live-tested first.
- OAuth/JWT, multi-tenant isolation, dashboard UI, or a managed message broker.
- High-volume marketing automation comparable to listmonk, Mautic, or a full
  notification platform.
- Public exposure merely because the local API starts successfully.

## Release gates

1. `uv sync --extra dev` succeeds from a clean checkout.
2. `uv run pytest -q`, Ruff, compile, and dependency audit pass.
3. A fake/local transport test proves payload and retry behavior.
4. An explicitly approved live ZeptoMail test produces provider evidence.
5. A deployed signed webhook test produces a receipt and a duplicate replay is
   acknowledged without double-counting.
6. Operations records the endpoint, secret ownership, backup, supervision, and
   rollback plan.

Until gates 4–6 are complete, the correct status is **verified local v3
engineering baseline; live delivery pending**.

See [V3-ARCHITECTURE-RESEARCH.md](V3-ARCHITECTURE-RESEARCH.md) for the
first-principles design, Python/tooling research, and competition comparison.
