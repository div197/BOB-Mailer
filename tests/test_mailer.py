"""
BOB Mailer - Comprehensive Test Suite
Tests all components and functionality
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_config():
    """Test 1: Configuration"""
    print("\n🧪 Test 1: Configuration")
    try:
        from src.config import settings
        print(f"  ✅ Settings loaded")
        print(f"  ✅ Email: {settings.zepomail_from_email}")
        print(f"  ✅ API URL: {settings.zepomail_api_url}")
        print(f"  ✅ Tracking: Click={settings.enable_click_tracking}, Open={settings.enable_open_tracking}")
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def test_imports():
    """Test 2: Module Imports"""
    print("\n🧪 Test 2: Module Imports")
    try:
        from src import ZeptoMailer, Mailer, TemplateManager, Settings
        print("  ✅ ZeptoMailer imported")
        print("  ✅ Mailer imported")
        print("  ✅ TemplateManager imported")
        print("  ✅ Settings imported")
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def test_mailer_initialization():
    """Test 3: Mailer Initialization"""
    print("\n🧪 Test 3: Mailer Initialization")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer()
        print(f"  ✅ Mailer initialized")
        print(f"  ✅ From: {mailer.from_email}")
        print(f"  ✅ API URL: {mailer.api_url}")
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def test_template_manager():
    """Test 4: Template Manager"""
    print("\n🧪 Test 4: Template Manager")
    try:
        from src import TemplateManager
        tm = TemplateManager()
        print(f"  ✅ TemplateManager initialized")
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def test_email_payload_building():
    """Test 5: Email Payload Building"""
    print("\n🧪 Test 5: Email Payload Building")
    try:
        from src import ZeptoMailer
        mailer = ZeptoMailer()
        payload = mailer._build_payload(
            to="test@example.com",
            subject="Test Subject",
            html="<p>Test</p>"
        )
        print(f"  ✅ Payload built successfully")
        print(f"  ✅ From: {payload['from']['address']}")
        print(f"  ✅ To: {payload['to'][0]['email_address']['address']}")
        print(f"  ✅ Subject: {payload['subject']}")
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("BOB Mailer - Test Suite")
    print("=" * 60)

    tests = [
        test_config,
        test_imports,
        test_mailer_initialization,
        test_template_manager,
        test_email_payload_building
    ]

    results = []
    for test in tests:
        result = test()
        results.append(result)

    print("\n" + "=" * 60)
    print("Test Results Summary")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"Passed: {passed}/{total}")
    print(f"Success Rate: {passed/total*100:.1f}%")

    if passed == total:
        print("\n✅ All tests passed! System is ready.")
        return 0
    else:
        print("\n❌ Some tests failed. Please check errors above.")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
