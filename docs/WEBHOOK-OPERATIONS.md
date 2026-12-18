# BOB Mailer Webhook Operations

Status: v3.1 runbook (durable `webhook_outbox` enabled)

This document explains what the ZeptoMail webhook feature does, what BOB
Mailer proves locally, and what is required for a live public webhook.

## What a webhook is

A webhook is an HTTP `POST` sent by ZeptoMail to BOB Mailer when an email event
happens. It lets BOB record provider evidence after the send request has been
accepted.

The important state distinction is:

```text
BOB sends email → ZeptoMail accepts request → ZeptoMail sends event →
BOB authenticates event → BOB records event → analytics/campaign state updates
```

An HTTP `201` from the send API proves provider acceptance. A `delivered`
webhook proves a later delivery event. An `opened` or `clicked` webhook proves
that ZeptoMail observed that activity. None of these states should be inferred
from another state.

ZeptoMail documents bounce, open, click, and feedback-loop webhooks. Its
dashboard also exposes delivered as a notification option for an existing
webhook. See the [official ZeptoMail webhook documentation](https://www.zoho.com/zeptomail/help/webhooks.html).

## BOB Mailer receiver

The production API route is:

```text
POST /api/webhooks/zeptomail
```

The route is intentionally public at the HTTP authorization layer so ZeptoMail
can reach it. It is not anonymous: the webhook handler requires the
`producer-signature` header by default.

The receiver currently performs these steps:

1. Preserve the raw request body.
2. Parse the `producer-signature` header.
3. Check the timestamp against `WEBHOOK_SIGNATURE_TTL_SECONDS`.
4. Require HMAC-SHA256.
5. URL-decode the `data=` form value and verify its Base64 MAC with
   `WEBHOOK_SECRET`.
6. Parse ZeptoMail's nested `event_message.email_info` and `event_data.details`
   shape.
7. Derive a stable event ID from `webhook_request_id` or a canonical payload
   hash.
8. Insert the event ID into the SQLite receipt ledger with `INSERT OR IGNORE`.
9. Process callbacks only once, updating analytics and campaign state where
   the event contains those references.

The relevant implementation is [src/webhooks.py](../src/webhooks.py), and the
HTTP route is in [src/api.py](../src/api.py).

## Required configuration

The webhook authentication key is separate from the ZeptoMail send-mail token.
Keep both outside Git and logs:

```dotenv
WEBHOOK_SECRET=use-the-key-configured-in-the-ZeptoMail-Webhooks-panel
WEBHOOK_REQUIRE_SIGNATURE=True
WEBHOOK_SIGNATURE_TTL_SECONDS=300
WEBHOOK_ALLOW_LEGACY_SIGNATURE=False
WEBHOOK_URL=https://mailer.example.com/api/webhooks/zeptomail
ENABLE_WEBHOOKS=True
```

Current truth: `WEBHOOK_SECRET` is provisioned in local `.env` (`0600`), while
`ENABLE_WEBHOOKS=False` and `WEBHOOK_URL` remains unset until you expose a
public HTTPS tunnel/proxy and register the callback in ZeptoMail.
`WEBHOOK_ALLOW_LEGACY_SIGNATURE=False` disables the timestamp-less pre-v3
raw-body HMAC fallback by default.

Quick HTTPS exposure for the running OrbStack container (`127.0.0.1:8090`):

```bash
cloudflared tunnel --url http://127.0.0.1:8090
```

For permanent production webhooks, use a named Cloudflare Tunnel or Caddy/nginx
TLS reverse proxy that forwards exact raw body bytes and headers.

For a live deployment, also require:

- a stable public HTTPS URL that reaches the running BOB API;
- a reverse proxy or tunnel that forwards the exact request body and headers;
- the same webhook authentication key configured in ZeptoMail and BOB;
- a durable SQLite path with backup/restore responsibility understood;
- request-body limits and signature verification left enabled;
- no API Bearer token requirement on the webhook path itself—the signature is
  the provider authentication mechanism.

## ZeptoMail dashboard setup

According to the official provider flow:

1. Open the relevant ZeptoMail Agent.
2. Open **Webhooks**.
3. Add a webhook.
4. Enter the public BOB URL and select the required notifications.
5. Configure the Agent's **Authentication Key**.
6. Put the same key in BOB's `WEBHOOK_SECRET`.
7. Use **Send Test** for each selected event type.

The provider's documented test controls cover soft bounce, hard bounce, open,
and click events. A real open or click test needs an email containing a
trackable HTML link and the recipient must open or click it. Do not treat a
send-API success response as a webhook test.

## Local verification

Run the focused webhook tests:

```bash
uv run --frozen --extra dev pytest -q tests/test_v3_contracts.py -k webhook
```

The local matrix should prove:

- official `ts=...;s=...;s-algorithm=HmacSHA256` parsing;
- URL-encoded `data=` bodies where spaces become `+`;
- correct signature acceptance;
- stale, malformed, or wrong-key signature rejection;
- nested delivered/bounce payload parsing;
- stable job/campaign reference extraction;
- first-event processing;
- duplicate event acknowledgment without duplicate callbacks;
- API-level HTTP `200` for accepted events and `400` for rejected events;
- migration-safe receipt persistence in SQLite.

Then run the complete local release gates:

```bash
uv run --frozen --extra dev pytest -q
uv run --frozen --extra dev ruff check src tests
uv run --frozen python -m compileall -q src tests
uv lock --check
uv run --frozen --extra dev pip-audit -r requirements.txt
```

## Live verification sequence

Do these in order and retain the evidence:

1. Confirm the public URL responds to the BOB API route.
2. Configure the webhook in the ZeptoMail Agent.
3. Use the ZeptoMail dashboard's test event.
4. Confirm the request reaches BOB with a valid signature.
5. Confirm the response is HTTP `200` and the receipt ledger contains the
   event ID.
6. Repeat the same event and confirm it is acknowledged as a duplicate without
   a second callback.
7. Send one controlled message only to the approved test mailbox when a real
   open/click event is required.
8. Confirm the webhook event's `client_reference`, `request_id`, or
   `email_reference` maps back to the correct BOB job.
9. Confirm the provider event and Gmail receipt separately.

The current POC has proven the send API and Gmail receipt. It has not proven
steps 1–6 against a public ZeptoMail callback until a public URL is configured
and the dashboard sends a real event.

## Durable outbox & callback reliability

Verified webhook events are committed atomically into both `webhook_receipts`
(idempotency ledger) and `webhook_outbox` (`status='pending'`) inside a single
SQLite `BEGIN IMMEDIATE` transaction before callbacks execute:

- If all callbacks (analytics, per-job `email_events` timeline, campaign
  status) succeed immediately, `webhook_outbox.status` transitions to
  `succeeded`.
- If any callback raises, `webhook_outbox` records `last_error`, schedules
  exponential backoff retry (`next_attempt_at`), and moves persistently failing
  events to `dead_letter` after `max_attempts` (default 5).
- `Scheduler` drains due `webhook_outbox` rows every 30 seconds, and operators
  can inspect counts via authenticated `GET /api/webhooks/outbox`.

The in-process `handle_async` helper remains optional for local experiments;
the synchronous API route backed by `webhook_outbox` is the durable path.

## Failure meanings

| Observation | Meaning | Next check |
|---|---|---|
| HTTP `201` from send API | ZeptoMail accepted the send request | Await provider event |
| Gmail message in Inbox | The message reached the test mailbox | Check webhook separately |
| HTTP `400 INVALID_SIGNATURE` | Body/header/key/timestamp verification failed | Compare raw body, key, and clock |
| HTTP `400` parse failure | Signature passed but payload shape was not understood | Preserve the provider payload and add a fixture |
| HTTP `200` with `duplicate: true` | Replay was safely acknowledged | Confirm callback count stayed one |
| No request reaches BOB | Public URL, DNS, TLS, proxy, or provider registration issue | Test the public URL independently |
| Event reaches BOB but analytics is unchanged | Callback or job reference mapping issue | Inspect event references and callback errors |

## Security rules

- Never put the send token or webhook authentication key in Git, screenshots,
  logs, tests, or chat.
- Keep signature verification enabled in every remotely reachable deployment.
- Do not accept a webhook because its JSON shape looks plausible; authenticate
  the raw signed body first.
- Keep replay protection enabled and retain the receipt ledger for the period
  in which provider retries are possible.
- Treat open and click data as sensitive event data; minimize retention and
  avoid logging IP addresses or user agents unnecessarily.
- A live webhook round trip is not complete until the public endpoint,
  signature, receipt ledger, callback, and provider event are all evidenced.
