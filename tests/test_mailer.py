"""
BOB Mailer - Comprehensive Test Suite
Break Ordinary Boundaries

Tests all components and functionality
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_config():
    """Test 1: Configuration"""
    print("\n[Test 1] Configuration")
    try:
        from src.config import settings
        print(f"  + Settings loaded")
        print(f"  + App: {settings.app_name}")
        print(f"  + Email: {settings.zepomail_from_email}")
        print(f"  + API URL: {settings.zepomail_api_url}")
        print(f"  + API Key: {'SET' if settings.zepomail_api_key else 'NOT SET'}")
        print(f"  + Tracking: Click={settings.enable_click_tracking}, Open={settings.enable_open_tracking}")
        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_imports():
    """Test 2: Module Imports"""
    print("\n[Test 2] Module Imports")
    try:
        from src import (
            ZeptoMailer, Mailer, TemplateManager, Settings,
            EmailQueue, get_queue, JobPriority,
            Database, EmailJob, JobStatus,
            Worker
        )
        print("  + ZeptoMailer imported")
        print("  + EmailQueue imported")
        print("  + Database imported")
        print("  + Worker imported")
        print("  + All core modules OK")
        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_mailer_initialization():
    """Test 3: Mailer Initialization"""
    print("\n[Test 3] Mailer Initialization")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer()
        print(f"  + Mailer created")
        print(f"  + From: {mailer.from_name} <{mailer.from_email}>")
        print(f"  + API URL: {mailer.api_url}")
        print(f"  + Retries: {mailer.max_retries}")
        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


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
        print(f"  + Job retrieved successfully")

        # Delete job
        repo.delete(job.id)
        print(f"  + Job deleted")

        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_queue():
    """Test 5: Queue System"""
    print("\n[Test 5] Queue System")
    try:
        from src.queue import get_queue, JobPriority

        queue = get_queue()
        print(f"  + Queue initialized")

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
        print(f"  + Test job cancelled")

        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_email_payload():
    """Test 6: Email Payload Building"""
    print("\n[Test 6] Email Payload Building")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer()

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
        assert payload['track_clicks'] == True
        assert payload['client_reference'] == "test-ref-123"

        print(f"  + Payload built correctly")
        print(f"  + From: {payload['from']['address']}")
        print(f"  + To count: {len(payload['to'])}")
        print(f"  + CC count: {len(payload.get('cc', []))}")
        print(f"  + Tracking enabled")

        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_template_manager():
    """Test 7: Template Manager"""
    print("\n[Test 7] Template Manager")
    try:
        from src import TemplateManager
        tm = TemplateManager()
        print(f"  + TemplateManager initialized")
        print(f"  + Templates dir: {tm.template_dir}")
        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def test_worker_init():
    """Test 8: Worker Initialization"""
    print("\n[Test 8] Worker Initialization")
    try:
        from src import Worker

        worker = Worker(poll_interval=0.5, max_jobs_per_cycle=5)
        print(f"  + Worker created")
        print(f"  + Poll interval: {worker.poll_interval}s")
        print(f"  + Max jobs/cycle: {worker.max_jobs_per_cycle}")

        # Check stats
        stats = worker.stats()
        print(f"  + Jobs processed: {stats['jobs_processed']}")

        return True
    except Exception as e:
        print(f"  - FAILED: {e}")
        return False


def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("BOB Mailer - Test Suite")
    print("Break Ordinary Boundaries")
    print("=" * 60)

    tests = [
        ("Configuration", test_config),
        ("Imports", test_imports),
        ("Mailer Init", test_mailer_initialization),
        ("Database", test_database),
        ("Queue", test_queue),
        ("Payload", test_email_payload),
        ("Templates", test_template_manager),
        ("Worker", test_worker_init),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"  - EXCEPTION: {e}")
            results.append((name, False))

    print("\n" + "=" * 60)
    print("Test Results Summary")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "PASS" if result else "FAIL"
        print(f"  [{status}] {name}")

    print()
    print(f"Passed: {passed}/{total}")
    print(f"Success Rate: {passed/total*100:.1f}%")

    if passed == total:
        print("\n All tests passed! BOB Mailer is ready.")
        return 0
    else:
        print("\n Some tests failed. Check errors above.")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
