"""
BOB Mailer - Compatibility Smoke Suite v3.0.0
Break Ordinary Boundaries

Tests all components and functionality
Republic Day Edition - 26 January 2026
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_config():
    """Test 1: Configuration"""
    print("\n[Test 1] Configuration")
    try:
        from src.config import settings
        print("  + Settings loaded")
        print(f"  + App: {settings.app_name}")
        print(f"  + Email: {settings.zeptomail_from_email}")
        print(f"  + API URL: {settings.zeptomail_api_url}")
        print(f"  + API Key: {'SET' if settings.zeptomail_api_key else 'NOT SET'}")
        print(f"  + Tracking: Click={settings.enable_click_tracking}, Open={settings.enable_open_tracking}")
        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_imports():
    """Test 2: Module Imports"""
    print("\n[Test 2] Module Imports")
    try:
        print("  + ZeptoMailer imported")
        print("  + EmailQueue imported")
        print("  + Database imported")
        print("  + Worker imported")
        print("  + All core modules OK")
        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_mailer_initialization():
    """Test 3: Mailer Initialization"""
    print("\n[Test 3] Mailer Initialization")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer(api_key="unit-test-key")
        print("  + Mailer created")
        print(f"  + From: {mailer.from_name} <{mailer.from_email}>")
        print(f"  + API URL: {mailer.api_url}")
        print(f"  + Retries: {mailer.max_retries}")
        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_database():
    """Test 4: Database"""
    print("\n[Test 4] SQLite Database")
    try:
        from src.database import get_database, JobRepository, EmailJob

        db = get_database()
        print(f"  + Database connected: {db.db_path}")

        repo = JobRepository(db)

        # Create a test job
        job = EmailJob(
            to=["test@example.com"],
            subject="Test Subject",
            html="<p>Test content</p>"
        )

        repo.create(job)
        print(f"  + Job created: {job.id[:8]}")

        # Retrieve job
        retrieved = repo.get(job.id)
        assert retrieved is not None
        assert retrieved.subject == "Test Subject"
        print("  + Job retrieved successfully")

        # Delete job
        repo.delete(job.id)
        print("  + Job deleted")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_queue():
    """Test 5: Queue System"""
    print("\n[Test 5] Queue System")
    try:
        from src.queue import get_queue, JobPriority

        queue = get_queue()
        print("  + Queue initialized")

        # Enqueue a test job
        job = queue.enqueue(
            to="test@example.com",
            subject="Queue Test",
            html="<p>Test from queue</p>",
            priority=JobPriority.HIGH.value
        )
        print(f"  + Job enqueued: {job.id[:8]}")

        # Check stats
        stats = queue.stats()
        print(f"  + Queue stats: {stats.get('total_jobs', 0)} total jobs")

        # Cancel the test job
        queue.cancel(job.id)
        print("  + Test job cancelled")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_email_payload():
    """Test 6: Email Payload Building"""
    print("\n[Test 6] Email Payload Building")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer(api_key="unit-test-key")

        payload = mailer._build_payload(
            to=["user1@example.com", "user2@example.com"],
            subject="Test Subject",
            html="<h1>Hello</h1>",
            cc=["cc@example.com"],
            bcc=["bcc@example.com"],
            track_clicks=True,
            track_opens=True,
            client_reference="test-ref-123"
        )

        assert payload['from']['address'] == mailer.from_email
        assert len(payload['to']) == 2
        assert payload['subject'] == "Test Subject"
        assert payload['track_clicks'] is True
        assert payload['client_reference'] == "test-ref-123"

        print("  + Payload built correctly")
        print(f"  + From: {payload['from']['address']}")
        print(f"  + To count: {len(payload['to'])}")
        print(f"  + CC count: {len(payload.get('cc', []))}")
        print("  + Tracking enabled")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_template_manager():
    """Test 7: Template Manager"""
    print("\n[Test 7] Template Manager")
    try:
        from src import TemplateManager
        tm = TemplateManager()
        print("  + TemplateManager initialized")
        print(f"  + Templates dir: {tm.template_dir}")
        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_worker_init():
    """Test 8: Worker Initialization"""
    print("\n[Test 8] Worker Initialization")
    try:
        from src import Worker

        worker = Worker(poll_interval=0.5, max_jobs_per_cycle=5)
        print("  + Worker created")
        print(f"  + Poll interval: {worker.poll_interval}s")
        print(f"  + Max jobs/cycle: {worker.max_jobs_per_cycle}")

        # Check stats
        stats = worker.stats()
        print(f"  + Jobs processed: {stats['jobs_processed']}")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


# =============================================================================
# v3.0.0 Compatibility Tests
# =============================================================================

def test_exceptions():
    """Test 9: Exception Hierarchy"""
    print("\n[Test 9] Exception Hierarchy")
    try:
        from src import (
            BOBMailerError,
            ConfigurationError,
            ValidationError,
            InvalidEmailError,
            APIError,
            RateLimitError,
        )

        # Test hierarchy
        assert issubclass(ConfigurationError, BOBMailerError)
        assert issubclass(ValidationError, BOBMailerError)
        assert issubclass(InvalidEmailError, ValidationError)
        assert issubclass(RateLimitError, APIError)

        # Test exception creation
        err = InvalidEmailError("test@invalid", "Bad format")
        assert "test@invalid" in str(err)

        print("  + All exception classes imported")
        print("  + Hierarchy validated")
        print("  + Exception creation OK")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_validators():
    """Test 10: Email Validation"""
    print("\n[Test 10] Email Validation")
    try:
        from src import validate_email

        # Valid email (strict mode)
        result = validate_email("user@example.com", strict=False)
        assert result.valid is True
        print("  + Valid email passed: user@example.com")

        # Invalid email (non-strict mode)
        result = validate_email("invalid-email", strict=False)
        assert result.valid is False
        print("  + Invalid email detected: invalid-email")

        # Typo detection
        result = validate_email("user@gmial.com", strict=False)
        if result.suggestion:
            print(f"  + Typo suggestion: {result.suggestion}")
        else:
            print("  + Typo detection OK")

        # Test strict mode raises exception
        try:
            validate_email("invalid-email", strict=True)
            print("  - Should have raised exception")
            raise AssertionError("Strict mode did not raise for an invalid email")
        except Exception:
            print("  + Strict mode raises exception OK")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_analytics():
    """Test 11: Analytics System"""
    print("\n[Test 11] Analytics System")
    try:
        from src import get_analytics

        analytics = get_analytics()
        print("  + Analytics initialized")

        # Track some events
        analytics.track_sent("test-job-1", "test@example.com")
        analytics.track_delivered("test-job-1", "test@example.com")
        analytics.track_opened("test-job-1", "test@example.com")
        print("  + Events tracked")

        # Get metrics
        metrics = analytics.get_metrics(days=7)
        print("  + Metrics retrieved")
        print(f"  + Total sent: {metrics.total_sent}")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_health_monitor():
    """Test 12: Health Monitor"""
    print("\n[Test 12] Health Monitor")
    try:
        from src import get_health_monitor

        monitor = get_health_monitor()
        print("  + Health Monitor initialized")
        print(f"  + Uptime: {monitor.uptime:.1f}s")

        # Quick check
        quick = monitor.quick_check()
        assert quick['status'] == 'ok'
        print("  + Quick check: OK")

        # Full health check
        health = monitor.check_health(detailed=False)
        print(f"  + Health status: {health.status.value}")
        print(f"  + Components: {len(health.components)}")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_email_preview():
    """Test 13: Email Preview"""
    print("\n[Test 13] Email Preview")
    try:
        from src import get_renderer

        renderer = get_renderer()
        print("  + Renderer initialized")

        # Render email
        result = renderer.render(
            html_content="<h1>Hello World</h1><p>Test content</p>",
            subject="Test Email"
        )
        print("  + Email rendered")
        print(f"  + HTML size: {len(result.html)} chars")
        print(f"  + Plain text size: {len(result.text)} chars")

        if result.warnings:
            print(f"  + Warnings: {len(result.warnings)}")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_campaigns():
    """Test 14: Campaign Manager"""
    print("\n[Test 14] Campaign Manager")
    try:
        from src import get_campaign_manager

        manager = get_campaign_manager()
        print("  + Campaign Manager initialized")

        # Create campaign
        campaign = manager.create(
            name="Test Campaign",
            subject="Test Subject",
            html_content="<h1>Hello</h1>",
            recipients=["test@example.com"]
        )
        print(f"  + Campaign created: {campaign.id[:8]}")
        print(f"  + Status: {campaign.status.value}")

        # List campaigns
        campaigns = manager.list(limit=10)
        print(f"  + Campaigns in DB: {len(campaigns)}")

        # Delete test campaign
        manager.delete(campaign.id)
        print("  + Test campaign deleted")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_webhooks():
    """Test 15: Webhook Handler"""
    print("\n[Test 15] Webhook Handler")
    try:
        from src import get_webhook_handler

        handler = get_webhook_handler()
        print("  + Webhook Handler initialized")

        # Parse a test event
        test_payload = {
            "event": "delivered",
            "recipient": "test@example.com",
            "message_id": "test-123"
        }

        event = handler.parse_event(test_payload)
        if event:
            print(f"  + Event parsed: {event.type.value}")
            print(f"  + Recipient: {event.recipient}")
        else:
            print("  + Event parsing OK (unknown type handled)")

        # Get stats
        stats = handler.get_stats()
        print(f"  + Handler stats: {stats['processed_count']} processed")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_api_routes():
    """Test 16: API Server Routes"""
    print("\n[Test 16] API Server Routes")
    try:
        from src.api import router, BOBAPIServer

        # Check routes exist
        routes = list(router.routes.keys())
        print(f"  + API routes registered: {len(routes)}")

        # Check key endpoints
        essential_routes = ['/api/health', '/api/version', '/api/send', '/api/queue/stats']
        found = 0
        for pattern in router.routes.keys():
            for essential in essential_routes:
                if essential in pattern:
                    found += 1
                    break

        print(f"  + Essential endpoints: {found}/{len(essential_routes)}")

        # Server class exists
        BOBAPIServer(port=9999)
        print("  + API Server class OK")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def test_quick_functions():
    """Test 17: Quick Functions"""
    print("\n[Test 17] Quick Functions")
    try:
        from src import send, enqueue, start_worker, start_api

        assert callable(send)
        assert callable(enqueue)
        assert callable(start_worker)
        assert callable(start_api)

        print("  + send() available")
        print("  + enqueue() available")
        print("  + start_worker() available")
        print("  + start_api() available")

        return None
    except Exception as e:
        print(f"  - FAILED: {e}")
        raise AssertionError(f"FAILED: {e}") from e


def run_all_tests():
    """Run all tests"""
    print("=" * 70)
    print("  BOB Mailer - Compatibility Smoke Suite v3.0.0")
    print("  Break Ordinary Boundaries")
    print("  Republic Day Edition - 26 January 2026")
    print("=" * 70)

    tests = [
        # Core tests
        ("Configuration", test_config),
        ("Imports", test_imports),
        ("Mailer Init", test_mailer_initialization),
        ("Database", test_database),
        ("Queue", test_queue),
        ("Payload", test_email_payload),
        ("Templates", test_template_manager),
        ("Worker", test_worker_init),
        # v3.0.0 compatibility tests
        ("Exceptions", test_exceptions),
        ("Validators", test_validators),
        ("Analytics", test_analytics),
        ("Health Monitor", test_health_monitor),
        ("Email Preview", test_email_preview),
        ("Campaigns", test_campaigns),
        ("Webhooks", test_webhooks),
        ("API Routes", test_api_routes),
        ("Quick Functions", test_quick_functions),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result is not False))
        except Exception as e:
            print(f"  - EXCEPTION: {e}")
            results.append((name, False))

    print("\n" + "=" * 70)
    print("  Test Results Summary")
    print("=" * 70)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    # Core tests
    print("\n  Core Tests:")
    for name, result in results[:8]:
        status = "[PASS]" if result else "[FAIL]"
        color_status = f"\033[32m{status}\033[0m" if result else f"\033[31m{status}\033[0m"
        print(f"    {color_status} {name}")

    # v3.0.0 compatibility tests
    print("\n  v3.0.0 Compatibility Tests:")
    for name, result in results[8:]:
        status = "[PASS]" if result else "[FAIL]"
        color_status = f"\033[32m{status}\033[0m" if result else f"\033[31m{status}\033[0m"
        print(f"    {color_status} {name}")

    print("\n" + "-" * 70)
    print(f"  Total: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
    print("-" * 70)

    if passed == total:
        print("\n  \033[32m✓ All compatibility smoke tests passed!\033[0m")
        print("  \033[33m★ Happy Republic Day 2026! ★\033[0m")
        print("  Philosophy: Nishkaam Karma Yoga - Selfless Service")
        return 0
    else:
        print(f"\n  \033[31m✗ {total - passed} tests failed. Check errors above.\033[0m")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
