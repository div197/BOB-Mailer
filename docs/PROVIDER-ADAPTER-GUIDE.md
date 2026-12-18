# BOB Mailer v3 — Provider Adapter Guide

This guide explains how to add a new delivery provider (such as Resend, Postmark, Amazon SES, or Mailgun) to BOB Mailer without modifying queue, worker, campaign, or API code.

---

## 1. The `EmailProvider` Contract

Every adapter implements the runtime-checkable protocol in [src/providers.py](../src/providers.py):

```python
class EmailProvider(Protocol):
    def send(self, **kwargs: Any) -> dict[str, Any]: ...
    def send_batch(self, emails: list[dict[str, Any]], **kwargs: Any) -> list[dict[str, Any]]: ...
    def test_connection(self) -> dict[str, Any]: ...
```

Reference implementations already in the repository:
- HTTP API adapter: [src/sender.py](../src/sender.py) (`ZeptoMailer`, registered as `"zeptomail"`)
- Stdlib SMTP adapter: [src/providers_smtp.py](../src/providers_smtp.py) (`SMTPMailer`, registered as `"smtp"`)

---

## 2. Required Adapter Invariants

1. **Sanitize at the Boundary**: Run `sanitize_email_request(...)` from `src/sanitize.py` before building any outbound wire payload. Raise `ValidationError` on invalid input.
2. **Normalized Return Dictionary**: `send()` must always return:
   ```python
   {
       "success": bool,          # True only when upstream accepted the submission
       "status_code": int,       # HTTP status (or 250 for SMTP accept, 0 for network/timeout)
       "request_id": str | None, # Upstream provider message/request identifier
       "message": str,           # Safe human-readable summary (never include secrets)
       "data": Any,              # Optional structured provider response
       "error": Any,             # None on success; safe error detail on failure
   }
   ```
3. **Retry Ownership**:
   - Disable transport-level automatic POST retries (e.g., `urllib3.Retry(total=0)`).
   - Accept `retry: bool = False` in `send()`. When `Worker` submits a queued job, it passes `retry=False` so the durable SQLite queue owns backoff and attempt accounting.
   - Map permanent client/address rejections (e.g., HTTP `400/401/403/422` or SMTP `5xx`) to `400 <= status_code < 500` (excluding `429`) so `Worker` fast-fails them to DLQ instead of burning retries.
   - Map transient rate limits (`429`), upstream `5xx`, SMTP `4xx`, or network timeouts (`0`) outside permanent 4xx so `Worker` retries with exponential backoff.
4. **Stable Correlation**: Always forward `client_reference` when supported (e.g., provider metadata field or `X-BOB-Client-Reference` header) so later webhooks correlate back to the local job or campaign.
5. **Truthful `test_connection()`**: Never send a real email or fake a live check inside `test_connection()`. Return configuration and endpoint readiness (`success`, `endpoint`/`api_url`, `from_email`, `api_key_set`).
6. **Secret Safety**: Store credentials in `src/config.py` with `repr=False`. Never log tokens, authorization headers, or raw secrets in exceptions or return dicts.

---

## 3. Registration & Testing Checklist

1. Add provider settings with `repr=False` secrets to `Settings` in `src/config.py` and document keys in `.env.example`.
2. Create `src/providers_<name>.py` implementing the adapter.
3. Register a lazy factory in `src/providers.py`:
   ```python
   def _myprovider_factory(**kwargs: Any) -> EmailProvider:
       from .providers_myprovider import MyProviderMailer
       return MyProviderMailer(**kwargs)

   provider_registry.register("myprovider", _myprovider_factory)
   ```
4. Add fake-transport regression tests in `tests/test_v3_contracts.py` proving:
   - `isinstance(get_provider("myprovider", ...), EmailProvider)`
   - Exact outbound payload/header contract (including `reply_to`, `cc`, `bcc`, `client_reference`, attachments)
   - Sanitization rejection on malformed input
   - Permanent vs transient failure `status_code` mapping
   - `test_connection()` does not trigger a network send
5. Run all local release gates (`pytest`, `ruff`, `compileall`, `uv lock --check`, `pip-audit`) before running a separate controlled self-only live smoke test.
