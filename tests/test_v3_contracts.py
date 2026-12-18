"""Executable v3 contracts for the agent-first delivery system."""

import base64
import hashlib
import hmac
import json
import sqlite3
import time
from datetime import UTC, datetime
from urllib.error import HTTPError
from urllib.parse import quote, quote_plus
from urllib.request import Request as URLRequest
from urllib.request import urlopen

import pytest

from src import __codename__, __version__
from src.api import BOBAPIServer
from src.campaigns import CampaignManager, VariantType
from src.config import Settings, settings
from src.database import Database, EmailJob, JobRepository, JobStatus, RateLimiter
from src.exceptions import ValidationError
from src.health import MetricsCollector
from src.preview import get_renderer
from src.providers import EmailProvider, get_provider, provider_registry
from src.sender import ZeptoMailer
from src.sanitize import sanitize_email_list, sanitize_email_request
from src.template_artifacts import (
    TemplateArtifact,
    TemplateArtifactReference,
    TemplateVariable,
    validate_template_artifact_reference,
)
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


def test_zeptomail_reply_to_uses_provider_payload_shape():
    mailer = ZeptoMailer(api_key="unit-test-key")
    payload = mailer._build_payload(
        to="person@example.com",
        subject="Subject",
        html="<p>Body</p>",
        reply_to="reply@example.com",
    )

    assert payload["reply_to"] == [{"address": "reply@example.com"}]


def test_email_renderer_produces_safe_html_and_plain_text_fallback():
    rendered = get_renderer().render(
        html_content=(
            '<table role="presentation"><tr><td>'
            '<h1>Self-only review</h1>'
            '<p>Unknown fields must not be guessed.</p>'
            '</td></tr></table>'
        ),
        subject="BOB self-test",
        preview_text="Self-only email rendering test",
    )

    assert "<html" in rendered.html
    assert "Self-only review" in rendered.html
    assert "Unknown fields must not be guessed." in rendered.text
    assert "<script" not in rendered.html.lower()
    assert "javascript:" not in rendered.html.lower()
    assert "{{" not in rendered.html
    assert "{%" not in rendered.html
    assert rendered.warnings == []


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


def _build_test_artifact(**overrides):
    values = {
        "artifact_id": "welcome",
        "revision": 1,
        "source_format": "markdown-jinja",
        "renderer": "bob-markdown",
        "source_revision": "git:abc123",
        "subject_template": "Welcome {{ name }}",
        "preview_text_template": "A message for {{ name }}",
        "html": "<p>Welcome to BOB Mailer.</p>",
        "text": "Welcome to BOB Mailer.",
        "variables": [
            {"name": "name", "type": "string"},
            {"name": "locale", "type": "string", "required": False, "default": "en-IN"},
        ],
        "legal_footer_required": True,
        "unsubscribe_required": True,
        "metadata": {"theme": "default", "audience": "customer"},
        "created_at": datetime(2026, 8, 14, 10, 0, tzinfo=UTC),
    }
    values.update(overrides)
    return TemplateArtifact.build(**values)


def test_template_artifact_hash_is_deterministic_and_round_trips():
    first = _build_test_artifact()
    second = _build_test_artifact(
        artifact_id="welcome-copy",
        revision=7,
        created_at=datetime(2026, 8, 15, 10, 0, tzinfo=UTC),
        variables=[
            {"name": "locale", "type": "string", "required": False, "default": "en-IN"},
            {"name": "name", "type": "string"},
        ],
        metadata={"audience": "customer", "theme": "default"},
    )

    assert first.content_sha256 == second.content_sha256
    assert first.canonical_content() == second.canonical_content()
    assert first.reference() == TemplateArtifactReference(
        artifact_id="welcome",
        revision=1,
        content_sha256=first.content_sha256,
    )
    assert TemplateArtifact.from_json(first.to_json()) == first
    assert first.to_json() == TemplateArtifact.from_json(first.to_json()).to_json()


def test_template_artifact_rejects_undeclared_tampered_and_uncompiled_content():
    with pytest.raises(ValueError, match="undeclared template variables"):
        _build_test_artifact(subject_template="Welcome {{ missing }}")

    with pytest.raises(ValueError, match="already be sanitized"):
        _build_test_artifact(subject_template="Welcome\n{{ name }}")

    with pytest.raises(ValueError, match="already be sanitized"):
        _build_test_artifact(html="<p>Welcome</p><script>alert(1)</script>")

    with pytest.raises(ValueError, match="unrendered template marker"):
        _build_test_artifact(html="<p>Welcome {{ name }}</p>")

    artifact = _build_test_artifact()
    tampered = artifact.to_dict()
    tampered["content_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="content_sha256"):
        TemplateArtifact.model_validate(tampered)

    with pytest.raises(ValueError, match="unique names"):
        _build_test_artifact(
            variables=[
                TemplateVariable(name="name"),
                TemplateVariable(name="name"),
            ]
        )


def test_template_artifact_reference_is_all_or_none():
    artifact = _build_test_artifact()
    reference = validate_template_artifact_reference(
        artifact.artifact_id,
        artifact.revision,
        artifact.content_sha256,
    )
    assert reference == artifact.reference()

    with pytest.raises(ValueError, match="supplied together"):
        validate_template_artifact_reference(artifact.artifact_id, None, artifact.content_sha256)

    with pytest.raises(ValueError):
        validate_template_artifact_reference(artifact.artifact_id, artifact.revision, "bad")

    with pytest.raises(ValueError, match="supplied together"):
        EmailJob(
            to=["person@example.com"],
            subject="Subject",
            html="<p>Body</p>",
            template_artifact_id=artifact.artifact_id,
        )


def test_template_artifact_provenance_persists_through_job_repository(tmp_path):
    artifact = _build_test_artifact()
    database = Database(str(tmp_path / "artifact-jobs.sqlite"))
    repository = JobRepository(database)
    reference = artifact.reference()
    job = repository.create(
        EmailJob(
            to=["person@example.com"],
            subject="Subject",
            html="<p>Body</p>",
            template_artifact_id=reference.artifact_id,
            template_artifact_revision=reference.revision,
            template_artifact_sha256=reference.content_sha256,
        )
    )

    stored = repository.get(job.id)
    assert stored is not None
    assert stored.template_artifact_id == reference.artifact_id
    assert stored.template_artifact_revision == reference.revision
    assert stored.template_artifact_sha256 == reference.content_sha256

    stored.template_artifact_revision = 2
    with pytest.raises(ValueError, match="immutable once queued"):
        repository.update(stored)

    stored = repository.get(job.id)
    assert stored is not None
    assert stored.template_artifact_revision == 1
    stored.status = JobStatus.SUBMITTED.value
    assert repository.update(stored) is True
    updated = repository.get(job.id)
    assert updated is not None
    assert updated.template_artifact_revision == 1

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with database.connection() as connection:
            connection.execute(
                "UPDATE email_jobs SET template_artifact_revision = 3 WHERE id = ?",
                (job.id,),
            )


def test_template_artifact_columns_are_added_to_existing_v2_database(tmp_path):
    database_path = tmp_path / "legacy-v2.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE email_jobs (
                id TEXT PRIMARY KEY,
                to_recipients TEXT NOT NULL,
                subject TEXT NOT NULL,
                html TEXT NOT NULL,
                priority INTEGER,
                status TEXT,
                scheduled_at TEXT,
                batch_id TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()

    Database(str(database_path))
    with sqlite3.connect(database_path) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(email_jobs)")
        }
    assert {
        "template_artifact_id",
        "template_artifact_revision",
        "template_artifact_sha256",
    } <= columns


def test_queue_rejects_partial_artifact_reference_and_persists_valid_reference(
    tmp_path, monkeypatch
):
    import src.api as api_module
    import src.queue as queue_module

    database = Database(str(tmp_path / "artifact-queue.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    class FakeRequest:
        def __init__(self, payload=None, params=None):
            self.json = payload
            self.request_id = "artifact-test-request"
            self.params = params or {}

        def get_param(self, name, default=None):
            return self.params.get(name, default)

    invalid_api_response = api_module.enqueue_email(
        FakeRequest(
            {
                "to": "person@example.com",
                "subject": "Subject",
                "html": "<p>Body</p>",
                "template_artifact_id": "welcome",
            }
        )
    )
    invalid_api_payload = json.loads(invalid_api_response[0])
    assert invalid_api_response[1] == 400
    assert invalid_api_payload["error"]["code"] == "INVALID_QUEUE_REQUEST"

    with pytest.raises(ValidationError, match="Invalid template artifact reference"):
        queue.enqueue(
            to="person@example.com",
            subject="Subject",
            html="<p>Body</p>",
            template_artifact_id="welcome",
        )

    artifact = _build_test_artifact()
    job = queue.enqueue(
        to="person@example.com",
        subject="Subject",
        html="<p>Body</p>",
        template_artifact_id=artifact.artifact_id,
        template_artifact_revision=artifact.revision,
        template_artifact_sha256=artifact.content_sha256,
    )
    assert job.template_artifact_id == artifact.artifact_id
    assert job.template_artifact_revision == artifact.revision
    assert job.template_artifact_sha256 == artifact.content_sha256

    valid_api_response = api_module.enqueue_email(
        FakeRequest(
            {
                "to": "person@example.com",
                "subject": "Subject",
                "html": "<p>Body</p>",
                "template_artifact_id": artifact.artifact_id,
                "template_artifact_revision": artifact.revision,
                "template_artifact_sha256": artifact.content_sha256,
            }
        )
    )
    valid_api_payload = json.loads(valid_api_response[0])
    assert valid_api_response[1] == 200
    assert valid_api_payload["data"]["template_artifact_id"] == artifact.artifact_id
    assert valid_api_payload["data"]["template_artifact_revision"] == artifact.revision
    assert valid_api_payload["data"]["template_artifact_sha256"] == artifact.content_sha256

    listed = api_module.list_jobs(FakeRequest(params={"limit": "50"}))
    listed_payload = json.loads(listed[0])
    listed_job = next(
        item for item in listed_payload["data"]["jobs"] if item["id"] == job.id
    )
    assert listed_job["template_artifact_sha256"] == artifact.content_sha256

    details = api_module.get_job(FakeRequest(), job.id)
    details_payload = json.loads(details[0])
    assert details_payload["data"]["template_artifact_id"] == artifact.artifact_id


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
    stale_signature = (
        f"ts={int(time.time() * 1000) - (settings.webhook_signature_ttl_seconds + 1) * 1000};"
        f"s={base64.b64encode(digest).decode()};"
        "s-algorithm=HmacSHA256"
    )

    assert first["success"] is True
    assert first["event_type"] == "bounced"
    assert duplicate["duplicate"] is True
    assert len(received) == 1
    assert received[0].recipient == "person@example.com"
    assert received[0].bounce_type == "hard"
    assert handler.verify_signature(raw_body, stale_signature) is False


def test_api_webhook_accepts_zeptomail_form_encoding_and_rejects_replay_or_bad_signature(
    tmp_path, monkeypatch
):
    import src.webhooks as webhooks_module

    secret = "api-webhook-test-secret"
    database = Database(str(tmp_path / "api-webhooks.sqlite"))
    handler = WebhookHandler(secret_key=secret, db=database)
    received = []
    handler._callbacks = {WebhookEventType.DELIVERED: [received.append]}
    monkeypatch.setattr(webhooks_module, "get_webhook_handler", lambda: handler)

    payload = {
        "event_name": "delivered",
        "webhook_request_id": "api-event-123",
        "event_message": {
            "email_info": {
                "to": [{"email_address": {"address": "person@example.com"}}],
                "email_reference": "provider-message-123",
                "client_reference": "job:job-123",
                "subject": "Subject with spaces",
            }
        },
        "event_data": {"details": {"time": "2026-08-14T12:00:00Z"}},
    }
    serialized = json.dumps(payload, separators=(",", ":"))
    raw_body = f"data={quote_plus(serialized)}".encode()
    digest = hmac.new(secret.encode(), serialized.encode(), hashlib.sha256).digest()
    encoded_signature = quote(base64.b64encode(digest).decode(), safe="")
    signature = (
        f"ts={int(time.time() * 1000)};"
        f"s={encoded_signature};"
        "s-algorithm=HmacSHA256"
    )
    bad_digest = hmac.new(b"wrong-secret", serialized.encode(), hashlib.sha256).digest()
    bad_signature = (
        f"ts={int(time.time() * 1000)};"
        f"s={quote(base64.b64encode(bad_digest).decode(), safe='')};"
        "s-algorithm=HmacSHA256"
    )

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    port = server._server.server_address[1]
    url = f"http://127.0.0.1:{port}/api/webhooks/zeptomail"
    request = URLRequest(
        url,
        data=raw_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "producer-signature": signature,
        },
    )

    try:
        with urlopen(request, timeout=3) as response:
            first_body = json.loads(response.read())
        assert first_body["success"] is True
        assert first_body["event_type"] == "delivered"
        assert received[0].job_id == "job-123"
        assert received[0].recipient == "person@example.com"

        with urlopen(request, timeout=3) as response:
            duplicate_body = json.loads(response.read())
        assert duplicate_body["duplicate"] is True
        assert len(received) == 1

        bad_request = URLRequest(
            url,
            data=raw_body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "producer-signature": bad_signature,
            },
        )
        with pytest.raises(HTTPError) as invalid:
            urlopen(bad_request, timeout=3)
        assert invalid.value.code == 400
    finally:
        server.stop()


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
