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


def test_zeptomail_normalizes_optional_zoho_enczapikey_prefix():
    mailer = ZeptoMailer(api_key="Zoho-enczapikey unit-test-prefixed-token")
    assert mailer.api_key == "unit-test-prefixed-token"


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


def test_settings_repr_hides_all_secrets():
    configured = Settings.model_validate(
        {
            "ZEPTOMAIL_API_KEY": "super-secret-send-key",
            "API_AUTH_TOKEN": "super-secret-api-token-value-12345",
            "WEBHOOK_SECRET": "super-secret-webhook-hmac-key",
            "NCERT_API_KEY": "super-secret-ncert-key",
        }
    )
    rendered = repr(configured)
    assert "super-secret-send-key" not in rendered
    assert "super-secret-api-token-value-12345" not in rendered
    assert "super-secret-webhook-hmac-key" not in rendered
    assert "super-secret-ncert-key" not in rendered


def test_html_sanitizer_blocks_obfuscated_xss_and_subject_preserves_spacing():
    from src.sanitize import sanitize_html, sanitize_subject

    assert sanitize_subject("Hello\nWorld").value == "Hello World"

    clean = "<p>Welcome to <strong>BOB Mailer</strong>.</p>"
    assert sanitize_html(clean).value == clean

    vectors = [
        "<details open ontoggle=alert(1)>x</details>",
        "<a href=javascript:alert(1)>click</a>",
        '<a href="&#106;avascript:alert(1)">click</a>',
        "<script>alert(1)</script >",
        "<svg onanimationstart=alert(1)><text>x</text></svg>",
    ]
    for vector in vectors:
        cleaned = sanitize_html(vector).value
        lowered = cleaned.lower()
        assert "alert(" not in lowered
        assert "ontoggle" not in lowered
        assert "javascript:" not in lowered
        assert "<script" not in lowered
        assert "<svg" not in lowered

    bad_reply = sanitize_email_request(
        to="user@example.com",
        subject="Hello",
        html="<p>Ok</p>",
        reply_to="bad\n@example.com",
    )
    assert bad_reply.valid is False

    bad_from_name = sanitize_email_request(
        to="user@example.com",
        subject="Hello",
        html="<p>Ok</p>",
        from_name="Sender\r\nBcc: evil@example.com",
    )
    assert bad_from_name.valid is False


def test_preview_sandboxes_iframe_and_prevents_script_breakout():
    from src.preview import EmailPreview

    preview = EmailPreview()
    pid = preview.create_preview("<p>Hi</p></script><script>alert(1)</script>", "Preview Subject")
    page = preview.get_preview(pid)
    assert page is not None
    assert 'sandbox=""' in page
    assert "</script><script>alert(1)" not in page


def test_database_cleanup_handles_email_events_fk_and_last_hour_stats(tmp_path):
    from datetime import timedelta
    from src.database import EmailEvent, EventRepository
    from src.time_utils import utc_now

    database = Database(str(tmp_path / "cleanup.sqlite"))
    jobs = JobRepository(database)
    events = EventRepository(database)

    old_ts = utc_iso(utc_now() - timedelta(days=45))
    old_job = jobs.create(
        EmailJob(
            to=["old@example.com"],
            subject="Old",
            html="<p>Old</p>",
            status=JobStatus.SUBMITTED.value,
            created_at=old_ts,
            completed_at=old_ts,
        )
    )
    events.create(EmailEvent(job_id=old_job.id, event_type="sent", recipient="old@example.com"))
    with database.connection() as conn:
        conn.execute(
            "INSERT INTO rate_limits (window_key, count, window_start) VALUES (?, 1, ?)",
            ("second:1", old_ts),
        )
        conn.commit()

    deleted = jobs.cleanup_old_jobs(days=30)
    assert deleted == 1
    assert jobs.get(old_job.id) is None
    with database.connection() as conn:
        remaining_rl = conn.execute("SELECT COUNT(*) FROM rate_limits").fetchone()[0]
    assert remaining_rl == 0

    stale_today = utc_iso(utc_now() - timedelta(hours=3))
    recent_now = utc_iso(utc_now() - timedelta(minutes=5))
    jobs.create(
        EmailJob(
            to=["earlier@example.com"],
            subject="Earlier",
            html="<p>Earlier</p>",
            status=JobStatus.SUBMITTED.value,
            created_at=stale_today,
            completed_at=stale_today,
        )
    )
    jobs.create(
        EmailJob(
            to=["recent@example.com"],
            subject="Recent",
            html="<p>Recent</p>",
            status=JobStatus.SUBMITTED.value,
            created_at=recent_now,
            completed_at=recent_now,
        )
    )
    stats = jobs.get_statistics()
    assert stats["last_hour_completed"] == 1


def test_worker_filters_cc_bcc_suppression_avoids_retry_storm_and_fast_fails_4xx(
    tmp_path, monkeypatch
):
    import src.queue as queue_module
    from src.worker import Worker

    database = Database(str(tmp_path / "worker.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()

    with database.connection() as conn:
        conn.execute(
            "INSERT INTO email_suppressions (email, reason, source, created_at) VALUES (?, ?, ?, ?)",
            ("blocked-cc@example.com", "hard_bounce", "auto", utc_iso()),
        )
        conn.execute(
            "INSERT INTO email_suppressions (email, reason, source, created_at) VALUES (?, ?, ?, ?)",
            ("blocked-bcc@example.com", "hard_bounce", "auto", utc_iso()),
        )
        conn.commit()

    calls = []

    class FakeProvider:
        def __init__(self, next_response):
            self.next_response = next_response

        def send(self, **kwargs):
            calls.append(kwargs)
            return self.next_response

        def send_batch(self, emails, **kwargs):
            return [self.send(**item) for item in emails]

        def test_connection(self):
            return {"success": True}

    ok_job = queue.enqueue(
        to=["ok@example.com"],
        cc=["blocked-cc@example.com", "ok-cc@example.com"],
        bcc=["blocked-bcc@example.com"],
        subject="Suppression test",
        html="<p>Hello</p>",
    )
    worker = Worker(queue=queue, mailer=FakeProvider({"success": True, "status_code": 201, "request_id": "req-1"}))
    claimed = queue.dequeue(worker_id=worker.worker_id)
    assert claimed is not None and claimed.id == ok_job.id
    worker._process_job(claimed)

    assert len(calls) == 1
    assert calls[0]["cc"] == ["ok-cc@example.com"]
    assert calls[0]["bcc"] is None
    assert calls[0]["retry"] is False
    assert repository.get(ok_job.id).status == JobStatus.SUBMITTED.value

    bad_job = queue.enqueue(to=["bad@example.com"], subject="Bad", html="<p>Bad</p>")
    worker.mailer = FakeProvider({"success": False, "status_code": 400, "message": "Invalid sender"})
    claimed_bad = queue.dequeue(worker_id=worker.worker_id)
    worker._process_job(claimed_bad)
    stored_bad = repository.get(bad_job.id)
    assert stored_bad is not None
    assert stored_bad.status == JobStatus.FAILED.value
    assert stored_bad.retries == 1

    transient_job = queue.enqueue(to=["temp@example.com"], subject="Temp", html="<p>Temp</p>")
    worker.mailer = FakeProvider({"success": False, "status_code": 503, "message": "Unavailable"})
    claimed_temp = queue.dequeue(worker_id=worker.worker_id)
    worker._process_job(claimed_temp)
    stored_temp = repository.get(transient_job.id)
    assert stored_temp is not None
    assert stored_temp.status == JobStatus.PENDING.value
    assert stored_temp.retries == 1


def test_scheduler_recovers_expired_lease_immediately_and_lowercases_bounces(
    tmp_path, monkeypatch
):
    from datetime import timedelta
    import src.database as db_module
    import src.queue as queue_module
    from src.analytics import Analytics
    from src.scheduler import Scheduler
    from src.time_utils import utc_now

    db_path = str(tmp_path / "sched.sqlite")
    database = Database(db_path)
    repository = JobRepository(database)
    analytics = Analytics(db_path)
    monkeypatch.setattr(db_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    job = repository.create(EmailJob(to=["a@example.com"], subject="S", html="<p>x</p>"))
    claimed = repository.claim_next_pending("w1", lease_seconds=300)
    assert claimed is not None
    expired = utc_iso(utc_now() - timedelta(seconds=10))
    with database.connection() as conn:
        conn.execute("UPDATE email_jobs SET lease_until = ? WHERE id = ?", (expired, claimed.id))
        conn.commit()

    analytics.track_bounced(job.id, "UpperCase@Example.COM", bounce_type="hard")

    scheduler = Scheduler(tick_interval=60.0)
    scheduler._task_recover_stale_jobs()
    scheduler._task_process_bounces()

    recovered = repository.get(job.id)
    assert recovered is not None
    assert recovered.status == JobStatus.PENDING.value
    assert recovered.worker_id is None

    with database.connection() as conn:
        row = conn.execute(
            "SELECT email FROM email_suppressions WHERE email = ?",
            ("uppercase@example.com",),
        ).fetchone()
    assert row is not None


def test_webhook_legacy_fallback_disabled_by_default_and_campaign_ref_parsing(
    tmp_path, monkeypatch
):
    from src.analytics import Analytics
    import src.analytics as analytics_module

    db_path = str(tmp_path / "wh.sqlite")
    database = Database(db_path)
    analytics = Analytics(db_path)
    monkeypatch.setattr(analytics_module, "get_analytics", lambda: analytics)
    monkeypatch.setattr(settings, "webhook_allow_legacy_signature", False)

    secret = "wh-secret-strong"
    handler = WebhookHandler(secret_key=secret, db=database)
    raw = b'{"event_name":"complained","recipient":"u@example.com"}'
    legacy_sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    assert handler.verify_signature(raw, legacy_sig) is False

    event = handler.parse_event(
        {
            "event_name": "complained",
            "webhook_request_id": "evt-cmp-1",
            "event_message": {
                "email_info": {
                    "to": [{"email_address": {"address": "u@example.com"}}],
                    "client_reference": "campaign:camp-42:u@example.com",
                }
            },
        }
    )
    assert event is not None
    assert event.campaign_id == "camp-42"
    assert event.job_id is None

    handler._process_event(event)
    metrics = analytics.get_metrics(days=0)
    assert metrics.total_complained == 1


def test_prometheus_histogram_label_format_and_queue_pagination(tmp_path, monkeypatch):
    import src.queue as queue_module

    metrics = MetricsCollector()
    metrics.observe("send_latency", 0.5, labels={"provider": "zeptomail"})
    exported = metrics.export_prometheus()
    assert 'bob_mailer_send_latency_count{provider="zeptomail"} 1' in exported
    assert 'bob_mailer_send_latency_sum{provider="zeptomail"} 0.5' in exported

    database = Database(str(tmp_path / "page.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()

    for idx in range(5):
        queue.enqueue(to=f"u{idx}@example.com", subject=f"S{idx}", html="<p>Body</p>")

    page_1 = queue.get_jobs(limit=2, offset=0)
    page_2 = queue.get_jobs(limit=2, offset=2)
    assert len(page_1) == 2
    assert len(page_2) == 2
    assert {j.id for j in page_1}.isdisjoint({j.id for j in page_2})


def test_deployment_guardrails_and_unified_supervisor_lifecycle(tmp_path, monkeypatch):
    import src.analytics as analytics_module
    import src.database as db_module
    import src.queue as queue_module
    from src.analytics import Analytics
    from src.supervisor import BOBSupervisor, validate_deployment_config

    weak_settings = Settings.model_validate(
        {
            "APP_ENV": "production",
            "API_AUTH_REQUIRED": True,
            "API_AUTH_TOKEN": "replace-with-a-long-random-token",
            "ENABLE_WEBHOOKS": True,
            "WEBHOOK_REQUIRE_SIGNATURE": True,
            "WEBHOOK_SECRET": "your_webhook_secret_here",
        }
    )
    errors = validate_deployment_config(host="0.0.0.0", config=weak_settings)
    assert len(errors) == 2

    strong_settings = Settings.model_validate(
        {
            "APP_ENV": "production",
            "API_AUTH_REQUIRED": True,
            "API_AUTH_TOKEN": "prod-token-with-sufficient-entropy-0123456789",
            "ENABLE_WEBHOOKS": True,
            "WEBHOOK_REQUIRE_SIGNATURE": True,
            "WEBHOOK_SECRET": "prod-webhook-secret-9876543210",
        }
    )
    assert validate_deployment_config(host="0.0.0.0", config=strong_settings) == []

    db_path = str(tmp_path / "supervisor.sqlite")
    database = Database(db_path)
    repository = JobRepository(database)
    analytics = Analytics(db_path)
    monkeypatch.setattr(db_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    monkeypatch.setattr(analytics_module, "get_analytics", lambda: analytics)
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "supervisor-test-token-0123456789abcdef")

    sent_payloads = []

    class FakeSupervisorProvider:
        def send(self, **kwargs):
            sent_payloads.append(kwargs)
            return {"success": True, "status_code": 201, "request_id": "sup-req-1"}

        def send_batch(self, emails, **kwargs):
            return [self.send(**item) for item in emails]

        def test_connection(self):
            return {"success": True}

    supervisor = BOBSupervisor(
        host="127.0.0.1",
        port=0,
        enable_worker=True,
        enable_scheduler=True,
        worker_poll_interval=0.05,
        scheduler_tick_interval=60.0,
        queue=queue,
        mailer=FakeSupervisorProvider(),
    )
    supervisor.start(blocking=False)
    base_url = f"http://127.0.0.1:{supervisor.bound_port}"

    try:
        with urlopen(f"{base_url}/api/health/live", timeout=3) as resp:
            assert resp.status == 200

        enqueue_req = URLRequest(
            f"{base_url}/api/queue/enqueue",
            data=json.dumps(
                {
                    "to": "sup@example.com",
                    "subject": "Unified Runtime",
                    "html": "<p>Delivered via supervisor</p>",
                }
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer supervisor-test-token-0123456789abcdef",
            },
        )
        with urlopen(enqueue_req, timeout=3) as resp:
            enqueued = json.loads(resp.read())
        assert enqueued["success"] is True
        job_id = enqueued["data"]["job_id"]

        deadline = time.time() + 3.0
        while time.time() < deadline:
            stored = repository.get(job_id)
            if stored and stored.status == JobStatus.SUBMITTED.value:
                break
            time.sleep(0.05)

        stored = repository.get(job_id)
        assert stored is not None
        assert stored.status == JobStatus.SUBMITTED.value
        assert stored.request_id == "sup-req-1"
        assert len(sent_payloads) == 1

        metrics_req = URLRequest(
            f"{base_url}/api/metrics",
            headers={"Authorization": "Bearer supervisor-test-token-0123456789abcdef"},
        )
        with urlopen(metrics_req, timeout=3) as resp:
            metrics_text = resp.read().decode("utf-8")
        assert "bob_mailer_api_requests_total" in metrics_text
        assert "bob_mailer_emails_submitted_total" in metrics_text

        from src.audit import AuditAction, get_audit_logger_for_db
        audit_entries = get_audit_logger_for_db(db_path).query(limit=20)
        recorded_actions = {entry.action for entry in audit_entries}
        assert AuditAction.QUEUE_ENQUEUE in recorded_actions
        assert AuditAction.EMAIL_SENT in recorded_actions
    finally:
        supervisor.stop()
        assert supervisor.status()["running"] is False


def test_idempotency_key_replays_identical_request_and_rejects_conflict(tmp_path, monkeypatch):
    import src.queue as queue_module

    database = Database(str(tmp_path / "idem.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "idem-api-token-0123456789abcdef01234")

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer idem-api-token-0123456789abcdef01234",
        "Idempotency-Key": "agent-retry-key-001",
    }
    payload = {"to": "idem@example.com", "subject": "Receipt", "html": "<p>Order #1</p>"}

    try:
        req1 = URLRequest(f"{base_url}/api/queue/enqueue", data=json.dumps(payload).encode(), headers=headers)
        with urlopen(req1, timeout=3) as resp1:
            body1 = json.loads(resp1.read())
            assert body1["data"]["idempotent_replayed"] is False
            assert resp1.headers.get("X-Idempotent-Replayed") is None

        req2 = URLRequest(f"{base_url}/api/queue/enqueue", data=json.dumps(payload).encode(), headers=headers)
        with urlopen(req2, timeout=3) as resp2:
            body2 = json.loads(resp2.read())
            assert body2["data"]["job_id"] == body1["data"]["job_id"]
            assert body2["data"]["idempotent_replayed"] is True
            assert resp2.headers.get("X-Idempotent-Replayed") == "true"

        assert repository.count_active() == 1

        mutated = {**payload, "subject": "Different Order #2"}
        req3 = URLRequest(f"{base_url}/api/queue/enqueue", data=json.dumps(mutated).encode(), headers=headers)
        with pytest.raises(HTTPError) as conflict:
            urlopen(req3, timeout=3)
        assert conflict.value.code == 409
        conflict_body = json.loads(conflict.value.read())
        assert conflict_body["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    finally:
        server.stop()


def test_durable_webhook_outbox_retries_failed_callbacks_and_dead_letters(tmp_path):
    from datetime import timedelta
    from src.time_utils import utc_now

    secret = "outbox-secret-0123456789"
    database = Database(str(tmp_path / "outbox.sqlite"))
    handler = WebhookHandler(secret_key=secret, db=database)

    attempts = {"count": 0}

    def flaky_callback(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("transient downstream outage")

    handler._callbacks = {WebhookEventType.DELIVERED: [flaky_callback]}

    def make_signed(event_id: str):
        payload = {
            "event_name": "delivered",
            "webhook_request_id": event_id,
            "event_message": {
                "email_info": {
                    "to": [{"email_address": {"address": "outbox@example.com"}}],
                }
            },
        }
        serialized = json.dumps(payload, separators=(",", ":"))
        raw_body = f"data={quote(serialized)}".encode()
        digest = hmac.new(secret.encode(), serialized.encode(), hashlib.sha256).digest()
        sig = (
            f"ts={int(time.time() * 1000)};"
            f"s={base64.b64encode(digest).decode()};"
            "s-algorithm=HmacSHA256"
        )
        return payload, raw_body, sig

    payload1, raw1, sig1 = make_signed("evt-flaky-1")
    first = handler.handle(payload1, signature=sig1, raw_body=raw1)
    assert first["success"] is True
    assert first["outbox_status"] == "pending_retry"
    assert handler.get_outbox_stats()["pending"] == 1

    # Make retry due immediately and drain via outbox processor
    past = utc_iso(utc_now() - timedelta(seconds=60))
    with database.connection() as conn:
        conn.execute("UPDATE webhook_outbox SET next_attempt_at = ? WHERE event_id = ?", (past, "evt-flaky-1"))
        conn.commit()

    summary = handler.process_outbox()
    assert summary["succeeded"] == 1
    assert attempts["count"] == 2
    assert handler.get_outbox_stats() == {"pending": 0, "succeeded": 1, "dead_letter": 0, "total": 1}

    # Verify persistent failure moves into dead_letter after max_attempts
    def always_fail(event):
        raise RuntimeError("permanent callback bug")

    handler._callbacks = {WebhookEventType.DELIVERED: [always_fail]}
    payload2, raw2, sig2 = make_signed("evt-dead-2")
    handler.handle(payload2, signature=sig2, raw_body=raw2)
    with database.connection() as conn:
        conn.execute("UPDATE webhook_outbox SET max_attempts = 2, next_attempt_at = ? WHERE event_id = ?", (past, "evt-dead-2"))
        conn.commit()
    dlq_summary = handler.process_outbox()
    assert dlq_summary["dead_letter"] == 1
    assert handler.get_outbox_stats()["dead_letter"] == 1


def test_per_job_timeline_events_and_dlq_replay_via_api(tmp_path, monkeypatch):
    import src.queue as queue_module

    database = Database(str(tmp_path / "dlq.sqlite"))
    repository = JobRepository(database)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "dlq-api-token-0123456789abcdef01234")

    job = queue.enqueue(to="dlq@example.com", subject="DLQ test", html="<p>Body</p>")
    claimed = queue.dequeue("worker-dlq")
    assert claimed is not None
    queue.fail(claimed, "Simulated permanent failure", retry=False)

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"
    auth = {"Authorization": "Bearer dlq-api-token-0123456789abcdef01234"}

    try:
        with urlopen(URLRequest(f"{base_url}/api/queue/jobs/{job.id}/events", headers=auth), timeout=3) as resp:
            events_data = json.loads(resp.read())["data"]
        assert [e["event_type"] for e in events_data["events"]] == ["enqueued", "processing", "failed"]

        with urlopen(URLRequest(f"{base_url}/api/queue/dlq", headers=auth), timeout=3) as resp:
            dlq_data = json.loads(resp.read())["data"]
        assert dlq_data["total"] == 1
        assert dlq_data["jobs"][0]["id"] == job.id

        retry_req = URLRequest(f"{base_url}/api/queue/jobs/{job.id}/retry", data=b"", headers=auth, method="POST")
        with urlopen(retry_req, timeout=3) as resp:
            replayed = json.loads(resp.read())["data"]
        assert replayed["status"] == "pending"
        assert replayed["retries"] == 0

        with urlopen(URLRequest(f"{base_url}/api/queue/jobs/{job.id}/events", headers=auth), timeout=3) as resp:
            events_after = json.loads(resp.read())["data"]
        assert events_after["events"][-1]["event_type"] == "replayed"
    finally:
        server.stop()


def test_smtp_provider_conforms_to_contract_and_handles_rfc8058_and_errors(monkeypatch):
    import smtplib
    from src.providers_smtp import SMTPMailer

    assert "smtp" in provider_registry.names()
    mailer = get_provider("smtp", host="127.0.0.1", port=1025, from_email="sender@example.com")
    assert isinstance(mailer, EmailProvider)
    assert isinstance(mailer, SMTPMailer)
    assert mailer.test_connection()["success"] is True

    sent_messages = []

    class FakeSMTPClient:
        def send_message(self, msg, from_addr=None, to_addrs=None):
            sent_messages.append((msg, from_addr, to_addrs))
            return {}

        def quit(self):
            return None

    monkeypatch.setattr(mailer, "_connect", lambda: FakeSMTPClient())
    res = mailer.send(
        to=["user@example.com"],
        cc=["cc@example.com"],
        bcc=["bcc@example.com"],
        reply_to="reply@example.com",
        subject="SMTP Contract",
        html="<p>Hello SMTP</p>",
        text="Hello SMTP",
        client_reference="smtp-ref-1",
        list_unsubscribe="<https://example.com/unsub?t=abc>",
        list_unsubscribe_post=True,
    )
    assert res["success"] is True
    assert res["status_code"] == 250
    assert res["request_id"]
    msg, from_addr, to_addrs = sent_messages[0]
    assert from_addr == "sender@example.com"
    assert to_addrs == ["user@example.com", "cc@example.com", "bcc@example.com"]
    assert msg["Reply-To"] == "reply@example.com"
    assert msg["X-BOB-Client-Reference"] == "smtp-ref-1"
    assert msg["List-Unsubscribe"] == "<https://example.com/unsub?t=abc>"
    assert msg["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"

    class FailingSMTPClient:
        def __init__(self, code):
            self.code = code

        def send_message(self, msg, from_addr=None, to_addrs=None):
            raise smtplib.SMTPResponseException(self.code, b"Mailbox error")

        def quit(self):
            return None

    monkeypatch.setattr(mailer, "_connect", lambda: FailingSMTPClient(550))
    perm = mailer.send(to="bad@example.com", subject="S", html="<p>x</p>")
    assert perm["success"] is False and perm["status_code"] == 400

    monkeypatch.setattr(mailer, "_connect", lambda: FailingSMTPClient(421))
    temp = mailer.send(to="temp@example.com", subject="S", html="<p>x</p>")
    assert temp["success"] is False and temp["status_code"] == 503


def test_sqlite_hot_backup_creates_readable_snapshot(tmp_path):
    database = Database(str(tmp_path / "live.sqlite"))
    repo = JobRepository(database)
    job = repo.create(EmailJob(to=["snap@example.com"], subject="Backup", html="<p>Safe</p>"))

    backup_path = str(tmp_path / "backups" / "snapshot.sqlite")
    info = database.backup(backup_path)
    assert info["size_bytes"] > 0

    restored_repo = JobRepository(Database(backup_path))
    restored = restored_repo.get(job.id)
    assert restored is not None
    assert restored.subject == "Backup"
    assert restored.to == ["snap@example.com"]


def test_openapi_spec_is_public_and_webhook_outbox_requires_auth(tmp_path, monkeypatch):
    import src.webhooks as webhooks_module

    database = Database(str(tmp_path / "openapi.sqlite"))
    handler = WebhookHandler(secret_key="sec-123", db=database)
    monkeypatch.setattr(webhooks_module, "get_webhook_handler", lambda: handler)
    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "openapi-token-0123456789abcdef0123")

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"

    try:
        with urlopen(f"{base_url}/api/openapi.json", timeout=3) as resp:
            spec = json.loads(resp.read())
        assert resp.status == 200
        assert spec["openapi"] == "3.1.0"
        assert "/api/queue/dlq" in spec["paths"]
        assert "/api/queue/jobs/{job_id}/events" in spec["paths"]
        assert "/api/webhooks/outbox" in spec["paths"]

        with pytest.raises(HTTPError) as unauth:
            urlopen(f"{base_url}/api/webhooks/outbox", timeout=3)
        assert unauth.value.code == 401

        auth_req = URLRequest(
            f"{base_url}/api/webhooks/outbox",
            headers={"Authorization": "Bearer openapi-token-0123456789abcdef0123"},
        )
        with urlopen(auth_req, timeout=3) as resp:
            outbox_body = json.loads(resp.read())
        assert outbox_body["success"] is True
        assert outbox_body["data"]["total"] == 0
    finally:
        server.stop()


def test_schema_migrations_reach_v4_and_artifact_registry_enforces_immutability(
    tmp_path, monkeypatch
):
    import src.database as db_module

    database = Database(str(tmp_path / "artifacts_v4.sqlite"))
    assert database.schema_version() == Database.CURRENT_SCHEMA_VERSION == 4

    artifact_repo = db_module.TemplateArtifactRepository(database)
    monkeypatch.setattr(db_module, "get_artifact_repository", lambda: artifact_repo)
    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "artifact-api-token-0123456789abcdef")

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer artifact-api-token-0123456789abcdef",
    }
    body = {
        "artifact_id": "welcome-v4",
        "revision": 1,
        "source_format": "html-compiled",
        "renderer": "bob-renderer",
        "subject_template": "Welcome aboard",
        "html": "<p>Welcome to BOB Mailer v3.2.</p>",
        "text": "Welcome to BOB Mailer v3.2.",
    }

    try:
        req1 = URLRequest(f"{base_url}/api/artifacts", data=json.dumps(body).encode(), headers=headers)
        with urlopen(req1, timeout=3) as resp1:
            pub1 = json.loads(resp1.read())["data"]
        assert pub1["artifact_id"] == "welcome-v4"
        assert len(pub1["content_sha256"]) == 64

        # Idempotent republish with identical content succeeds
        req2 = URLRequest(f"{base_url}/api/artifacts", data=json.dumps(body).encode(), headers=headers)
        with urlopen(req2, timeout=3) as resp2:
            pub2 = json.loads(resp2.read())["data"]
        assert pub2["content_sha256"] == pub1["content_sha256"]

        # Conflicting content for the same revision returns 409 ARTIFACT_CONFLICT
        mutated = {**body, "html": "<p>Tampered copy</p>"}
        req3 = URLRequest(f"{base_url}/api/artifacts", data=json.dumps(mutated).encode(), headers=headers)
        with pytest.raises(HTTPError) as conflict:
            urlopen(req3, timeout=3)
        assert conflict.value.code == 409
        assert json.loads(conflict.value.read())["error"]["code"] == "ARTIFACT_CONFLICT"

        # GET listing and retrieval work
        with urlopen(URLRequest(f"{base_url}/api/artifacts", headers=headers), timeout=3) as resp_list:
            listed = json.loads(resp_list.read())["data"]
        assert listed["total"] == 1

        with urlopen(URLRequest(f"{base_url}/api/artifacts/welcome-v4?revision=1", headers=headers), timeout=3) as resp_get:
            fetched = json.loads(resp_get.read())["data"]
        assert fetched["content_sha256"] == pub1["content_sha256"]

        # Direct SQL mutation is blocked by SQLite trigger
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            with database.connection() as conn:
                conn.execute(
                    "UPDATE template_artifacts SET content_sha256 = ? WHERE artifact_id = ?",
                    ("0" * 64, "welcome-v4"),
                )
    finally:
        server.stop()


def test_rfc8058_one_click_unsubscribe_end_to_end(tmp_path, monkeypatch):
    import src.analytics as analytics_module
    import src.campaigns as campaigns_module
    import src.database as db_module
    from src.analytics import Analytics
    from src.unsubscribe import build_rfc8058_headers, generate_unsubscribe_token

    db_path = str(tmp_path / "unsub.sqlite")
    database = Database(db_path)
    analytics = Analytics(db_path)
    campaigns = CampaignManager(db_path)
    monkeypatch.setattr(db_module, "get_database", lambda: database)
    monkeypatch.setattr(analytics_module, "get_analytics", lambda: analytics)
    monkeypatch.setattr(campaigns_module, "get_campaign_manager", lambda: campaigns)
    monkeypatch.setattr(settings, "webhook_secret", "rfc8058-signing-secret-0123456789abcdef")

    camp = campaigns.create(
        name="Digest",
        subject="Weekly Digest",
        html_content="<p>News</p>",
        recipients=["reader@example.com"],
    )
    campaigns.schedule(camp.id, utc_iso())

    hdrs = build_rfc8058_headers(
        "https://mailer.example.com",
        "reader@example.com",
        campaign_id=camp.id,
        mailto="unsub@example.com",
    )
    assert hdrs["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "https://mailer.example.com/api/unsubscribe/" in hdrs["List-Unsubscribe"]
    assert "mailto:unsub@example.com?subject=unsubscribe" in hdrs["List-Unsubscribe"]

    # Verify ZeptoMailer forwards mime_headers
    zm = ZeptoMailer(api_key="unit-test-key")
    zp = zm._build_payload(
        to="reader@example.com",
        subject="Weekly Digest",
        html="<p>News</p>",
        list_unsubscribe=hdrs["List-Unsubscribe"],
        list_unsubscribe_post=True,
    )
    assert zp["mime_headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"

    token = generate_unsubscribe_token("reader@example.com", campaign_id=camp.id)
    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"

    try:
        # Missing RFC 8058 form body must return 400 INVALID_UNSUBSCRIBE_REQUEST
        bad_body = URLRequest(
            f"{base_url}/api/unsubscribe/{token}",
            data=b"wrong=1",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with pytest.raises(HTTPError) as exc1:
            urlopen(bad_body, timeout=3)
        assert exc1.value.code == 400
        assert json.loads(exc1.value.read())["error"]["code"] == "INVALID_UNSUBSCRIBE_REQUEST"

        # Tampered token must return 400 INVALID_UNSUBSCRIBE_TOKEN
        bad_tok = URLRequest(
            f"{base_url}/api/unsubscribe/forged.token",
            data=b"List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with pytest.raises(HTTPError) as exc2:
            urlopen(bad_tok, timeout=3)
        assert exc2.value.code == 400
        assert json.loads(exc2.value.read())["error"]["code"] == "INVALID_UNSUBSCRIBE_TOKEN"

        # Valid RFC 8058 POST suppresses email, updates campaign, and tracks analytics
        good_req = URLRequest(
            f"{base_url}/api/unsubscribe/{token}",
            data=b"List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urlopen(good_req, timeout=3) as resp:
            res = json.loads(resp.read())
        assert resp.status == 200 and res["data"]["unsubscribed"] is True

        with database.connection() as conn:
            sup = conn.execute(
                "SELECT reason, source FROM email_suppressions WHERE email = ?",
                ("reader@example.com",),
            ).fetchone()
        assert sup is not None and sup["reason"] == "unsubscribed" and sup["source"] == "rfc8058"
        assert analytics.get_metrics(days=0).total_unsubscribed == 1
        assert campaigns.get(camp.id).total_unsubscribed == 1
    finally:
        server.stop()


def test_mcp_stdio_server_handles_initialize_list_and_tool_calls(tmp_path, monkeypatch):
    import src.database as db_module
    import src.queue as queue_module
    from src.mcp_server import BOBMCPServer

    database = Database(str(tmp_path / "mcp.sqlite"))
    repository = JobRepository(database)
    artifact_repo = db_module.TemplateArtifactRepository(database)
    monkeypatch.setattr(db_module, "get_database", lambda: database)
    monkeypatch.setattr(db_module, "get_artifact_repository", lambda: artifact_repo)
    monkeypatch.setattr(queue_module, "get_database", lambda: database)
    monkeypatch.setattr(queue_module, "get_job_repository", lambda: repository)
    monkeypatch.setattr(queue_module, "get_rate_limiter", lambda: RateLimiter(database))
    queue = queue_module.EmailQueue()
    monkeypatch.setattr(queue_module, "get_queue", lambda: queue)

    mcp = BOBMCPServer()
    init_resp = mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "bob-mailer"
    assert mcp.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = mcp.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {"bob_enqueue_email", "bob_get_job", "bob_list_dlq", "bob_list_artifacts"} <= tool_names

    enq_resp = mcp.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "bob_enqueue_email",
                "arguments": {
                    "to": ["agent@example.com"],
                    "subject": "MCP Enqueue",
                    "html": "<p>From MCP</p>",
                    "idempotency_key": "mcp-key-1",
                },
            },
        }
    )
    assert enq_resp["result"]["isError"] is False
    enq_data = json.loads(enq_resp["result"]["content"][0]["text"])
    job_id = enq_data["job_id"]

    get_resp = mcp.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "bob_get_job", "arguments": {"job_id": job_id}},
        }
    )
    job_data = json.loads(get_resp["result"]["content"][0]["text"])
    assert job_data["id"] == job_id
    assert [e["event_type"] for e in job_data["events"]] == ["enqueued"]


def test_api_rate_limiter_enforces_429_and_exempts_liveness_probes(monkeypatch):
    import src.api as api_module

    api_module.api_rate_limiter.reset()
    monkeypatch.setattr(settings, "api_auth_required", True)
    monkeypatch.setattr(settings, "api_auth_token", "rl-api-token-0123456789abcdef012345")
    monkeypatch.setattr(settings, "api_rate_limit_per_minute", 2)

    server = BOBAPIServer(host="127.0.0.1", port=0)
    server.start(blocking=False)
    base_url = f"http://127.0.0.1:{server.port}"
    auth = {"Authorization": "Bearer rl-api-token-0123456789abcdef012345"}

    try:
        for _ in range(2):
            with urlopen(URLRequest(f"{base_url}/api/queue/stats", headers=auth), timeout=3) as r:
                assert r.status == 200

        with pytest.raises(HTTPError) as limited:
            urlopen(URLRequest(f"{base_url}/api/queue/stats", headers=auth), timeout=3)
        assert limited.value.code == 429
        assert limited.value.headers.get("Retry-After") == "60"

        # Public liveness probe stays exempt
        with urlopen(f"{base_url}/api/health/live", timeout=3) as live:
            assert live.status == 200
    finally:
        server.stop()
        api_module.api_rate_limiter.reset()


def test_public_agent_manifests_and_static_openapi_stay_in_sync():
    from pathlib import Path
    from src.api import build_openapi_spec
    from src.version import __version__

    repo_root = Path(__file__).resolve().parent.parent

    # 1. Static docs/openapi.json matches live build_openapi_spec()
    static_openapi = json.loads((repo_root / "docs" / "openapi.json").read_text(encoding="utf-8"))
    assert static_openapi == build_openapi_spec()
    assert len(static_openapi["paths"]) == 26

    # 2. MCP Registry server.json matches release version and repo identity
    server_manifest = json.loads((repo_root / "server.json").read_text(encoding="utf-8"))
    assert server_manifest["name"] == "io.github.div197/bob-mailer"
    assert server_manifest["version"] == __version__
    assert server_manifest["repository"]["url"] == "https://github.com/div197/BOB-Mailer"

    # 3. Portable Agent Skill has valid frontmatter and truth-boundary rules
    skill_text = (
        repo_root / "skills" / "bob-mailer-operator" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert skill_text.startswith("---\nname: bob-mailer-operator\n")
    assert "Submitted != Delivered" in skill_text
    assert "bob_enqueue_email" in skill_text
    assert (repo_root / "VERSION").read_text(encoding="utf-8").strip() == __version__
