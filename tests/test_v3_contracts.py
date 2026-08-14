"""Executable v3 contracts for the agent-first delivery system."""

import base64
import hashlib
import hmac
import json
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request as URLRequest
from urllib.request import urlopen

import pytest

from src import __codename__, __version__
from src.api import BOBAPIServer
from src.campaigns import CampaignManager, VariantType
from src.config import Settings, settings
from src.database import Database, EmailJob, JobRepository, JobStatus, RateLimiter
from src.health import MetricsCollector
from src.providers import EmailProvider, get_provider, provider_registry
from src.sender import ZeptoMailer
from src.sanitize import sanitize_email_list, sanitize_email_request
from src.templates import TemplateManager
from src.time_utils import parse_datetime, utc_iso
from src.webhooks import WebhookEventType, WebhookHandler


def test_v3_release_and_aware_time_contract():
    assert __version__ == "3.0.0"
    assert __codename__ == "Stithaprajna"
    parsed = parse_datetime(utc_iso())
    assert parsed is not None
    assert parsed.tzinfo is not None


def test_provider_registry_keeps_application_code_provider_neutral():
    assert "zeptomail" in provider_registry.names()
    provider = get_provider("zeptomail", api_key="unit-test-key")
    assert isinstance(provider, EmailProvider)


def test_legacy_provider_env_typo_is_a_migration_alias():
    configured = Settings.model_validate(
        {
            "ZEPOMAIL_API_KEY": "legacy-token",
            "ZEPTOMAIL_FROM_EMAIL": "canonical@example.com",
        }
    )
    assert configured.zeptomail_api_key == "legacy-token"
    assert configured.zeptomail_from_email == "canonical@example.com"


def test_provider_retry_reuses_one_payload_without_transport_retry(monkeypatch):
    mailer = ZeptoMailer(api_key="unit-test-key")
    mailer.max_retries = 1
    mailer.retry_delay = 0
    payload = {"client_reference": "stable-reference", "subject": "Subject"}
    attempts = []

    def fake_send(request_payload):
        attempts.append(request_payload)
        if len(attempts) == 1:
            return {"success": False, "status_code": 503, "message": "busy"}
        return {"success": True, "status_code": 202, "request_id": "provider-1"}

    monkeypatch.setattr(mailer, "_send_request", fake_send)
    result = mailer._send_with_retry(payload)

    assert result["success"] is True
    assert len(attempts) == 2
    assert attempts[0] is payload
    assert attempts[1] is payload


def test_job_claim_is_single_owner_and_leased(tmp_path):
    database = Database(str(tmp_path / "jobs.sqlite"))
    repository = JobRepository(database)
    repository.create(
        EmailJob(to=["person@example.com"], subject="Subject", html="<p>Body</p>")
    )

    first = repository.claim_next_pending("worker-a", lease_seconds=60)
    second = repository.claim_next_pending("worker-b", lease_seconds=60)

    assert first is not None
    assert first.status == "processing"
    assert first.worker_id == "worker-a"
    assert first.lease_until is not None
    assert second is None

    stored = repository.get(first.id)
    assert stored is not None
    assert stored.worker_id == "worker-a"
    assert stored.status == "processing"
    assert repository.release_claim(first.id, "worker-a") is True
    released = repository.get(first.id)
    assert released is not None
    assert released.status == "pending"
    assert released.worker_id is None


def test_queue_completion_records_submission_not_delivery(tmp_path, monkeypatch):
    import src.queue as queue_module

    database = Database(str(tmp_path / "submission.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))

    job = repository.create(
        EmailJob(to=["person@example.com"], subject="Subject", html="<p>Body</p>")
    )
    queue = queue_module.EmailQueue()
    queue.complete(job, result={"accepted": True}, request_id="provider-1")

    stored = repository.get(job.id)
    assert stored is not None
    assert stored.status == JobStatus.SUBMITTED.value
    assert stored.submitted_at is not None
    assert stored.completed_at == stored.submitted_at


def test_rate_limiter_peek_does_not_consume_a_token(tmp_path):
    limiter = RateLimiter(Database(str(tmp_path / "limits.sqlite")))

    assert limiter.peek("minute", 1) is True
    assert limiter.check_limit("minute", 1, 60) is True
    assert limiter.peek("minute", 1) is False
    assert limiter.check_limit("minute", 1, 60) is False


def test_multi_window_rate_limit_rejection_does_not_consume_partial_quota(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_second", 2)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    monkeypatch.setattr(settings, "rate_limit_per_hour", 10)
    monkeypatch.setattr(settings, "rate_limit_per_day", 10)
    database = Database(str(tmp_path / "atomic-limits.sqlite"))
    limiter = RateLimiter(database)

    assert limiter.is_allowed() is True
    assert limiter.is_allowed() is False

    with database.connection() as conn:
        second_count = conn.execute(
            "SELECT count FROM rate_limits WHERE window_key LIKE 'second:%'"
        ).fetchone()["count"]
        minute_count = conn.execute(
            "SELECT count FROM rate_limits WHERE window_key LIKE 'minute:%'"
        ).fetchone()["count"]
    assert second_count == 1
    assert minute_count == 1


def test_prometheus_metric_names_and_label_values_are_escaped():
    metrics = MetricsCollector()
    metrics.increment("delivery_total", labels={"provider": 'zepto"mail\n'})
    exported = metrics.export_prometheus()
    assert 'provider="zepto\\"mail\\n"' in exported
    with pytest.raises(ValueError):
        metrics.increment("not valid")


def test_sanitization_rejects_partial_or_control_character_recipient_lists():
    result = sanitize_email_list(["good@example.com", "bad\n@example.com"])
    assert result.valid is False
    assert result.errors

    request = sanitize_email_request(
        to=["good@example.com", "bad\n@example.com"],
        subject="Subject",
        html="<p>Body</p>",
    )
    assert request.valid is False
    assert request.errors


def test_templates_are_strict_without_breaking_optional_fields(tmp_path):
    manager = TemplateManager(str(tmp_path / "templates"))
    rendered = manager.render(
        "notification",
        {"title": "Update", "name": "Reader", "message": "Body"},
    )

    assert "Update" in rendered
    assert "Body" in rendered
    with pytest.raises(ValueError):
        manager.render("../notification", {})


def test_campaign_persistence_and_monotonic_recipient_metrics(tmp_path):
    manager = CampaignManager(str(tmp_path / "campaigns.sqlite"))
    campaign = manager.create(
        name="Release",
        subject="Release subject",
        html_content="<p>Release body</p>",
        recipients=["Person@Example.com"],
    )
    assert campaign.recipients == ["person@example.com"]

    first = manager.add_variant(
        campaign.id, "Subject A", VariantType.SUBJECT, "A", weight=1.0
    )
    second = manager.add_variant(
        campaign.id, "Subject B", VariantType.SUBJECT, "B", weight=1.0
    )
    assert first is not None
    assert second is not None
    stored = manager.get(campaign.id)
    assert stored is not None
    assert len(stored.variants) == 2

    manager.schedule(campaign.id, utc_iso())
    assert manager.update_recipient_status(
        campaign.id, "person@example.com", "delivered"
    ) is True
    updated = manager.get(campaign.id)
    assert updated is not None
    assert updated.total_sent == 1
    assert updated.total_delivered == 1

    with pytest.raises(ValueError):
        manager.update_recipient_status(
            campaign.id, "person@example.com", "delivered, total_sent = 999"
        )


def test_zeptomail_producer_signature_and_webhook_receipt_idempotency(tmp_path):
    secret = "webhook-test-secret"
    database = Database(str(tmp_path / "webhooks.sqlite"))
    handler = WebhookHandler(secret_key=secret, db=database)
    received = []
    handler._callbacks = {WebhookEventType.BOUNCED: [received.append]}

    payload = {
        "event_name": "hard_bounce",
        "webhook_request_id": "event-123",
        "event_message": {
            "email_info": {
                "to": [{"email_address": {"address": "person@example.com"}}],
                "email_reference": "job-123",
            }
        },
        "event_data": {"details": {"reason": "mailbox unavailable"}},
    }
    serialized = json.dumps(payload, separators=(",", ":"))
    raw_body = f"data={quote(serialized)}".encode()
    digest = hmac.new(secret.encode(), serialized.encode(), hashlib.sha256).digest()
    signature = (
        f"ts={int(time.time() * 1000)};"
        f"s={base64.b64encode(digest).decode()};"
        "s-algorithm=HmacSHA256"
    )

    first = handler.handle(payload, signature=signature, raw_body=raw_body)
    duplicate = handler.handle(payload, signature=signature, raw_body=raw_body)

    assert first["success"] is True
    assert first["event_type"] == "bounced"
    assert duplicate["duplicate"] is True
    assert len(received) == 1
    assert received[0].recipient == "person@example.com"
    assert received[0].bounce_type == "hard"


def test_api_is_public_for_liveness_but_protected_for_operational_routes():
    previous_required = settings.api_auth_required
    previous_token = settings.api_auth_token
    previous_max_body = settings.api_max_body_bytes
    settings.api_auth_required = True
    settings.api_auth_token = "test-api-token"
    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    port = server._server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"

    try:
        with urlopen(f"{base_url}/api/health/live", timeout=3) as response:
            assert response.status == 200

        with pytest.raises(HTTPError) as unauthorized:
            urlopen(f"{base_url}/api/no-such-operational-route", timeout=3)
        assert unauthorized.value.code == 401
        assert unauthorized.value.headers.get("X-Request-ID")

        authorized_request = URLRequest(
            f"{base_url}/api/no-such-operational-route",
            headers={"Authorization": "Bearer test-api-token"},
        )
        with pytest.raises(HTTPError) as not_found:
            urlopen(authorized_request, timeout=3)
        assert not_found.value.code == 404

        settings.api_max_body_bytes = 8
        oversized = URLRequest(
            f"{base_url}/api/version",
            data=b'{"too":"large"}',
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as too_large:
            urlopen(oversized, timeout=3)
        assert too_large.value.code == 413
    finally:
        server.stop()
        settings.api_auth_required = previous_required
        settings.api_auth_token = previous_token
        settings.api_max_body_bytes = previous_max_body
