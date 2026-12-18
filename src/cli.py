"""
BOB Mailer - CLI
Break Ordinary Boundaries

Beautiful command-line interface with colors and progress
"""

import argparse
import html as html_utils
import sys
import time
import logging

from .config import settings
from .time_utils import utc_now
from .version import __version__


# =============================================================================
# ANSI Color Codes
# =============================================================================

class Colors:
    """ANSI color codes for terminal output"""
    # Reset
    RESET = '\033[0m'

    # Regular colors
    BLACK = '\033[30m'
    RED = '\033[31m'
    GREEN = '\033[32m'
    YELLOW = '\033[33m'
    BLUE = '\033[34m'
    MAGENTA = '\033[35m'
    CYAN = '\033[36m'
    WHITE = '\033[37m'

    # Bold
    BOLD = '\033[1m'
    BOLD_RED = '\033[1;31m'
    BOLD_GREEN = '\033[1;32m'
    BOLD_YELLOW = '\033[1;33m'
    BOLD_BLUE = '\033[1;34m'
    BOLD_MAGENTA = '\033[1;35m'
    BOLD_CYAN = '\033[1;36m'
    BOLD_WHITE = '\033[1;37m'

    # Background
    BG_RED = '\033[41m'
    BG_GREEN = '\033[42m'
    BG_YELLOW = '\033[43m'
    BG_BLUE = '\033[44m'

    # Dim
    DIM = '\033[2m'

    @classmethod
    def disable(cls):
        """Disable colors (for non-TTY output)"""
        for attr in dir(cls):
            if not attr.startswith('_') and attr.isupper():
                setattr(cls, attr, '')


# Disable colors if not a TTY
if not sys.stdout.isatty():
    Colors.disable()


# =============================================================================
# Console Output Helpers
# =============================================================================

def print_banner():
    """Print beautiful BOB Mailer banner"""
    banner = f"""
{Colors.BOLD_CYAN}╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║   {Colors.BOLD_MAGENTA}██████╗  ██████╗ ██████╗ {Colors.BOLD_WHITE}    ███╗   ███╗ █████╗ ██╗██╗{Colors.BOLD_CYAN}      ║
║   {Colors.BOLD_MAGENTA}██╔══██╗██╔═══██╗██╔══██╗{Colors.BOLD_WHITE}    ████╗ ████║██╔══██╗██║██║{Colors.BOLD_CYAN}      ║
║   {Colors.BOLD_MAGENTA}██████╔╝██║   ██║██████╔╝{Colors.BOLD_WHITE}    ██╔████╔██║███████║██║██║{Colors.BOLD_CYAN}      ║
║   {Colors.BOLD_MAGENTA}██╔══██╗██║   ██║██╔══██╗{Colors.BOLD_WHITE}    ██║╚██╔╝██║██╔══██║██║██║{Colors.BOLD_CYAN}      ║
║   {Colors.BOLD_MAGENTA}██████╔╝╚██████╔╝██████╔╝{Colors.BOLD_WHITE}    ██║ ╚═╝ ██║██║  ██║██║███████╗{Colors.BOLD_CYAN}  ║
║   {Colors.BOLD_MAGENTA}╚═════╝  ╚═════╝ ╚═════╝ {Colors.BOLD_WHITE}    ╚═╝     ╚═╝╚═╝  ╚═╝╚═╝╚══════╝{Colors.BOLD_CYAN}  ║
║                                                                  ║
║              {Colors.BOLD_YELLOW}★ Break Ordinary Boundaries ★{Colors.BOLD_CYAN}                    ║
║                                                                  ║
║   {Colors.DIM}Enterprise Email System v3.0.0 Agent-First{Colors.BOLD_CYAN}                 ║
║   {Colors.DIM}Dedicated to: Surendra Singh Chouhan{Colors.BOLD_CYAN}                        ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝{Colors.RESET}
"""
    print(banner)


def success(msg: str):
    """Print success message"""
    print(f"{Colors.BOLD_GREEN}✓{Colors.RESET} {msg}")


def error(msg: str):
    """Print error message"""
    print(f"{Colors.BOLD_RED}✗{Colors.RESET} {msg}")


def warning(msg: str):
    """Print warning message"""
    print(f"{Colors.BOLD_YELLOW}⚠{Colors.RESET} {msg}")


def info(msg: str):
    """Print info message"""
    print(f"{Colors.BOLD_BLUE}ℹ{Colors.RESET} {msg}")


def header(msg: str):
    """Print section header"""
    print(f"\n{Colors.BOLD_CYAN}━━━ {msg} ━━━{Colors.RESET}")


def key_value(key: str, value: str, indent: int = 0):
    """Print key-value pair"""
    spaces = "  " * indent
    print(f"{spaces}{Colors.DIM}{key}:{Colors.RESET} {Colors.WHITE}{value}{Colors.RESET}")


def table_row(cols: list, widths: list):
    """Print table row"""
    row = ""
    for col, width in zip(cols, widths, strict=True):
        row += f"{str(col):<{width}} "
    print(row)


def progress_bar(current: int, total: int, width: int = 40, prefix: str = ""):
    """Print progress bar"""
    if total == 0:
        pct = 0
    else:
        pct = current / total
    filled = int(width * pct)
    bar = "█" * filled + "░" * (width - filled)
    print(f"\r{prefix} {Colors.CYAN}{bar}{Colors.RESET} {Colors.BOLD}{pct*100:.1f}%{Colors.RESET}", end="", flush=True)


def spinner(msg: str, duration: float = 0.5):
    """Show spinner animation"""
    chars = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    start = time.time()
    i = 0
    while time.time() - start < duration:
        print(f"\r{Colors.CYAN}{chars[i % len(chars)]}{Colors.RESET} {msg}", end="", flush=True)
        time.sleep(0.1)
        i += 1
    print(f"\r{Colors.BOLD_GREEN}✓{Colors.RESET} {msg}")


# =============================================================================
# Command Handlers
# =============================================================================

def cmd_send(args):
    """Send a single email immediately"""
    from .providers import get_provider
    from .validators import validate_email

    header("Sending Email")

    try:
        # Validate recipient
        result = validate_email(args.to, strict=False)
        if not result.valid:
            error(f"Invalid email: {args.to}")
            return 1
        if result.warnings:
            for w in result.warnings:
                warning(w)

        info(f"Recipient: {Colors.BOLD}{args.to}{Colors.RESET}")
        info(f"Subject: {Colors.BOLD}{args.subject}{Colors.RESET}")

        spinner(f"Connecting to {settings.email_provider} API", 0.3)

        mailer = get_provider()

        spinner("Sending email", 0.2)

        result = mailer.send(
            to=args.to,
            subject=args.subject,
            html=args.html or f"<p>{html_utils.escape(args.text or 'Hello from BOB Mailer!')}</p>",
            text=args.text,
            from_email=args.from_email,
            from_name=args.from_name,
            track_clicks=not args.no_tracking,
            track_opens=not args.no_tracking
        )

        print()
        if result['success']:
            success("Email sent successfully!")
            key_value("Request ID", result.get('request_id', 'N/A'))
            key_value("Status Code", str(result['status_code']))
            return 0
        else:
            error(f"Failed to send: {result['message']}")
            return 1

    except Exception as e:
        error(f"Error: {e}")
        return 1


def cmd_enqueue(args):
    """Add email to queue"""
    from .queue import get_queue, JobPriority

    header("Adding to Queue")

    try:
        queue = get_queue()

        priority_map = {
            'critical': (JobPriority.CRITICAL.value, Colors.BOLD_RED),
            'high': (JobPriority.HIGH.value, Colors.BOLD_YELLOW),
            'normal': (JobPriority.NORMAL.value, Colors.WHITE),
            'low': (JobPriority.LOW.value, Colors.DIM),
            'bulk': (JobPriority.BULK.value, Colors.DIM)
        }
        priority, color = priority_map.get(args.priority, (JobPriority.NORMAL.value, Colors.WHITE))

        info(f"Recipient: {Colors.BOLD}{args.to}{Colors.RESET}")
        info(f"Subject: {Colors.BOLD}{args.subject}{Colors.RESET}")
        info(f"Priority: {color}{args.priority.upper()}{Colors.RESET}")

        job = queue.enqueue(
            to=args.to,
            subject=args.subject,
            html=args.html or f"<p>{html_utils.escape(args.text or 'Hello from BOB Mailer!')}</p>",
            text=args.text,
            priority=priority
        )

        print()
        success("Email queued successfully!")
        key_value("Job ID", job.id)
        key_value("Status", "pending")

        return 0

    except Exception as e:
        error(f"Error: {e}")
        return 1


def cmd_worker(args):
    """Start the worker daemon"""
    from .worker import Worker

    setup_logging(args.verbose)
    print_banner()

    header("Starting Worker")

    info(f"Poll Interval: {Colors.BOLD}{args.interval}s{Colors.RESET}")
    info(f"Max Jobs/Cycle: {Colors.BOLD}{args.max_jobs}{Colors.RESET}")
    print()

    print(f"{Colors.DIM}Press Ctrl+C to stop{Colors.RESET}")
    print()

    worker = Worker(
        poll_interval=args.interval,
        max_jobs_per_cycle=args.max_jobs
    )

    # Add callbacks for visual feedback
    def on_complete(job, result):
        success(f"Job {job.id[:8]} completed")

    def on_error(job, err):
        error(f"Job {job.id[:8]} failed: {err}")

    worker.on_complete(on_complete)
    worker.on_error(on_error)

    worker.start()
    return 0


def cmd_stats(args):
    """Show queue and analytics statistics"""
    from .queue import get_queue
    from .analytics import get_analytics

    header("BOB Mailer Statistics")

    queue = get_queue()
    stats = queue.stats()

    # Queue stats
    print(f"\n{Colors.BOLD}Queue Status{Colors.RESET}")
    print(f"{'─' * 40}")

    total = stats.get('total_jobs', 0)
    by_status = stats.get('by_status', {})

    key_value("Total Jobs", str(total), 1)
    print()

    # Status breakdown with colored bars
    status_colors = {
        'pending': Colors.YELLOW,
        'processing': Colors.CYAN,
        'submitted': Colors.GREEN,
        'completed': Colors.GREEN,
        'failed': Colors.RED,
        'cancelled': Colors.DIM,
        'scheduled': Colors.BLUE
    }

    max_count = max(by_status.values()) if by_status else 1
    for status, count in by_status.items():
        color = status_colors.get(status, Colors.WHITE)
        bar_len = int((count / max_count) * 20) if max_count > 0 else 0
        bar = "█" * bar_len + "░" * (20 - bar_len)
        print(f"  {status:<12} {color}{bar}{Colors.RESET} {count}")

    # Analytics summary
    try:
        analytics = get_analytics()
        metrics = analytics.get_metrics(days=7)

        print(f"\n{Colors.BOLD}Last 7 Days Performance{Colors.RESET}")
        print(f"{'─' * 40}")

        key_value("Emails Sent", str(metrics.total_sent), 1)
        key_value("Delivered", f"{metrics.total_delivered} ({Colors.GREEN}{metrics.delivery_rate:.1f}%{Colors.RESET})", 1)
        key_value("Opened", f"{metrics.total_opened} ({Colors.CYAN}{metrics.open_rate:.1f}%{Colors.RESET})", 1)
        key_value("Clicked", f"{metrics.total_clicked} ({Colors.BLUE}{metrics.click_rate:.1f}%{Colors.RESET})", 1)
        if metrics.total_bounced > 0:
            key_value("Bounced", f"{metrics.total_bounced} ({Colors.RED}{metrics.bounce_rate:.1f}%{Colors.RESET})", 1)

    except Exception:
        pass  # Analytics not available

    print()
    return 0


def cmd_status(args):
    """Check job status"""
    from .queue import get_queue

    queue = get_queue()
    job = queue.get_job(args.job_id)

    if not job:
        error(f"Job not found: {args.job_id}")
        return 1

    header(f"Job {job.id[:8]}")

    # Status with color
    status_colors = {
        'pending': (Colors.YELLOW, "⏳"),
        'processing': (Colors.CYAN, "⚙"),
        'submitted': (Colors.GREEN, "✓"),
        'completed': (Colors.GREEN, "✓"),
        'failed': (Colors.RED, "✗"),
        'cancelled': (Colors.DIM, "⊘"),
        'scheduled': (Colors.BLUE, "📅")
    }
    color, icon = status_colors.get(job.status, (Colors.WHITE, "•"))

    print(f"\n  Status: {color}{icon} {job.status.upper()}{Colors.RESET}")
    print()

    key_value("Recipients", ', '.join(job.to), 1)
    key_value("Subject", job.subject, 1)
    key_value("Priority", str(job.priority), 1)
    key_value("Retries", f"{job.retries}/{job.max_retries}", 1)

    print()
    key_value("Created", job.created_at, 1)
    if job.scheduled_at:
        key_value("Scheduled", job.scheduled_at, 1)
    if job.started_at:
        key_value("Started", job.started_at, 1)
    if job.submitted_at:
        key_value("Submitted", job.submitted_at, 1)
    if job.completed_at:
        key_value("Completed", job.completed_at, 1)

    if job.request_id:
        print()
        key_value("Request ID", job.request_id, 1)

    if job.error:
        print()
        print(f"  {Colors.RED}Error: {job.error}{Colors.RESET}")

    events = queue.get_job_events(job.id)
    if events:
        print(f"\n  {Colors.BOLD}Timeline ({len(events)} events){Colors.RESET}")
        for ev in events[-10:]:
            print(f"    {Colors.DIM}{ev.timestamp[:19]}{Colors.RESET}  {Colors.CYAN}{ev.event_type:<12}{Colors.RESET} {ev.recipient or ''}")

    print()
    return 0


def cmd_list(args):
    """List jobs"""
    from .queue import get_queue

    queue = get_queue()
    jobs = queue.get_jobs(status=args.status, limit=args.limit)

    if args.status:
        header(f"Jobs ({args.status})")
    else:
        header("All Jobs")

    if not jobs:
        info("No jobs found.")
        return 0

    # Table header
    print()
    print(f"  {Colors.BOLD}{'ID':<10} {'STATUS':<12} {'PRIORITY':<10} {'TO':<25} {'SUBJECT':<25}{Colors.RESET}")
    print(f"  {'─' * 85}")

    # Status colors
    status_colors = {
        'pending': Colors.YELLOW,
        'processing': Colors.CYAN,
        'submitted': Colors.GREEN,
        'completed': Colors.GREEN,
        'failed': Colors.RED,
        'cancelled': Colors.DIM,
        'scheduled': Colors.BLUE
    }

    for job in jobs:
        color = status_colors.get(job.status, Colors.WHITE)
        to_str = ', '.join(job.to)
        if len(to_str) > 23:
            to_str = to_str[:21] + '..'
        subject = job.subject[:23] + '..' if len(job.subject) > 25 else job.subject

        print(f"  {job.id[:8]:<10} {color}{job.status:<12}{Colors.RESET} {job.priority:<10} {to_str:<25} {subject:<25}")

    print()
    info(f"Total: {len(jobs)} jobs")
    return 0


def cmd_cancel(args):
    """Cancel a job"""
    from .queue import get_queue

    queue = get_queue()

    if queue.cancel(args.job_id):
        success(f"Job {args.job_id[:8]} cancelled")
        return 0
    else:
        error("Could not cancel (not found or already processed)")
        return 1


def cmd_dlq(args):
    """Inspect or replay permanently failed (dead-letter) jobs"""
    from .queue import get_queue

    queue = get_queue()
    if args.action == 'list':
        header("Dead-Letter Queue (Failed Jobs)")
        jobs = queue.list_dead_letter(limit=args.limit or 50)
        if not jobs:
            info("No failed jobs in dead-letter queue.")
            return 0
        print()
        for job in jobs:
            to_str = ', '.join(job.to)
            print(f"  {Colors.BOLD_RED}{job.id[:8]}{Colors.RESET}  {to_str}  |  {job.subject[:40]}")
            print(f"    retries={job.retries}/{job.max_retries}  error={job.error or 'unknown'}")
        print()
        info(f"Total failed jobs: {len(jobs)}")
        return 0
    elif args.action == 'replay':
        if not args.job_id:
            error("Job ID is required for replay")
            return 1
        try:
            job = queue.replay_dead_letter(args.job_id)
            if not job:
                error(f"Job not found: {args.job_id}")
                return 1
            success(f"Replayed job {job.id[:8]} back to pending")
            return 0
        except Exception as exc:
            error(f"Could not replay job: {exc}")
            return 1
    error(f"Unknown dlq action: {args.action}")
    return 1


def cmd_mcp(args):
    """Start the zero-dependency JSON-RPC 2.0 MCP stdio server."""
    from .mcp_server import BOBMCPServer

    return BOBMCPServer().run_stdio()


def cmd_artifact(args):
    """Manage immutable Template Artifact v1 revisions in the local registry."""
    import json
    from pathlib import Path
    from .database import get_artifact_repository
    from .template_artifacts import TemplateArtifact

    repo = get_artifact_repository()
    if args.action == 'list':
        header("Published Template Artifacts")
        items = repo.list_artifacts(limit=args.limit or 50)
        if not items:
            info("No template artifacts published.")
            return 0
        print()
        for item in items:
            print(
                f"  {Colors.BOLD}{item['artifact_id']}{Colors.RESET} rev={item['revision']}  "
                f"sha256={item['content_sha256'][:12]}  ({item['source_format']}/{item['renderer']})"
            )
        print()
        info(f"Total: {len(items)} artifact revisions")
        return 0
    elif args.action == 'show':
        if not args.artifact_id:
            error("Artifact ID is required for show")
            return 1
        artifact = repo.get(args.artifact_id, revision=args.revision)
        if not artifact:
            error(f"Artifact not found: {args.artifact_id}")
            return 1
        print(json.dumps(artifact.to_dict(), indent=2))
        return 0
    elif args.action == 'publish':
        if not args.file:
            error("--file path to TemplateArtifact JSON is required for publish")
            return 1
        try:
            raw = Path(args.file).read_text(encoding="utf-8")
            data = json.loads(raw)
            artifact = (
                TemplateArtifact.model_validate(data)
                if data.get("content_sha256")
                else TemplateArtifact.build(**data)
            )
            published = repo.publish(artifact)
            success(
                f"Published {published.artifact_id} rev={published.revision} "
                f"(sha256={published.content_sha256[:12]})"
            )
            return 0
        except Exception as exc:
            error(f"Failed to publish artifact: {exc}")
            return 1
    error(f"Unknown artifact action: {args.action}")
    return 1


def cmd_backup(args):
    """Create a consistent hot SQLite backup of the main (and audit) databases"""
    from .database import get_database
    from .audit import derive_audit_db_path
    from pathlib import Path

    header("SQLite Hot Backup")
    try:
        db = get_database()
        result = db.backup(args.output)
        success(f"Main database backed up to {result['destination']} ({result['size_bytes']} bytes)")
        audit_src = Path(derive_audit_db_path(db.db_path))
        if audit_src.exists():
            from .audit import get_audit_logger_for_db
            out_path = Path(result['destination'])
            audit_dest = out_path.with_name(f"{out_path.stem}_audit{out_path.suffix or '.db'}")
            import sqlite3
            with get_audit_logger_for_db(db.db_path)._connection() as src_conn:
                dst_conn = sqlite3.connect(str(audit_dest))
                try:
                    src_conn.backup(dst_conn)
                finally:
                    dst_conn.close()
            success(f"Audit database backed up to {audit_dest} ({audit_dest.stat().st_size} bytes)")
        return 0
    except Exception as exc:
        error(f"Backup failed: {exc}")
        return 1


def cmd_cleanup(args):
    """Cleanup old jobs"""
    from .queue import get_queue

    header("Cleanup")

    info(f"Deleting jobs older than {args.days} days...")

    queue = get_queue()
    count = queue.cleanup(days=args.days)

    success(f"Deleted {count} old jobs")
    return 0


def cmd_test(args):
    """Send test email"""
    from .providers import get_provider

    print_banner()
    header("Test Email")

    try:
        mailer = get_provider()
        connection = mailer.test_connection()

        key_value("Provider", settings.email_provider, 1)
        key_value("API URL", connection.get("api_url", "configured"), 1)
        key_value(
            "From",
            f"{connection.get('from_name', 'configured')} "
            f"<{connection.get('from_email', 'configured')}>",
            1,
        )
        key_value("To", args.to, 1)

        print()
        spinner("Sending test email", 0.5)

        result = mailer.send(
            to=args.to,
            subject=f"BOB Mailer Test - {utc_now().strftime('%Y-%m-%d %H:%M')}",
            html=f"""
            <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
                <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; border-radius: 16px; text-align: center; color: white;">
                    <h1 style="margin: 0; font-size: 28px;">BOB Mailer</h1>
                    <p style="margin: 10px 0 0 0; opacity: 0.9;">Break Ordinary Boundaries</p>
                </div>

                <div style="padding: 30px 0;">
                    <h2 style="color: #1e40af; margin-bottom: 20px;">Test Email Successful!</h2>
                    <p style="color: #374151; line-height: 1.6;">
                        Your BOB Mailer system is configured correctly and working perfectly.
                    </p>

                    <div style="background: #f3f4f6; padding: 20px; border-radius: 12px; margin: 20px 0;">
                        <p style="margin: 0; color: #6b7280;">
                            <strong>Timestamp:</strong> {utc_now().isoformat()}<br>
                            <strong>Version:</strong> {__version__}
                        </p>
                    </div>
                </div>

                <div style="border-top: 1px solid #e5e7eb; padding-top: 20px; text-align: center;">
                    <p style="color: #9ca3af; font-size: 14px; margin: 0;">
                        Dedicated to: Surendra Singh Chouhan<br>
                        Philosophy: Nishkaam Karma Yoga - Selfless Service
                    </p>
                </div>
            </div>
            """,
            track_clicks=True,
            track_opens=True,
            client_reference="bob-test-cli"
        )

        print()
        if result['success']:
            print(f"\n  {Colors.BG_GREEN}{Colors.WHITE} SUCCESS {Colors.RESET}\n")
            key_value("Status Code", str(result['status_code']), 1)
            key_value("Request ID", result.get('request_id', 'N/A'), 1)
            key_value("Message", result.get('message', 'OK'), 1)
            print()
            info(f"Check {Colors.BOLD}{args.to}{Colors.RESET} for the test email!")
            return 0
        else:
            print(f"\n  {Colors.BG_RED}{Colors.WHITE} FAILED {Colors.RESET}\n")
            key_value("Status Code", str(result['status_code']), 1)
            key_value("Error", result['message'], 1)
            return 1

    except Exception as e:
        error(f"Error: {e}")
        return 1


def cmd_config(args):
    """Show configuration"""
    header("Configuration")

    print(f"\n{Colors.BOLD}Application{Colors.RESET}")
    key_value("Name", settings.app_name, 1)
    key_value("Environment", settings.app_env, 1)
    key_value("Debug", str(settings.debug), 1)
    key_value("Log Level", settings.log_level, 1)

    print(f"\n{Colors.BOLD}Provider ({settings.email_provider}){Colors.RESET}")
    key_value("Provider", settings.email_provider, 1)
    key_value("API URL", settings.zeptomail_api_url, 1)
    key_value("From Email", settings.zeptomail_from_email, 1)
    key_value("From Name", settings.zeptomail_from_name, 1)
    api_key_raw = settings.zeptomail_api_key.strip()
    if not api_key_raw:
        api_status = f"{Colors.RED}Not Set{Colors.RESET}"
    elif api_key_raw == "your_zeptomail_api_key_here":
        api_status = f"{Colors.YELLOW}Placeholder (replace before live send){Colors.RESET}"
    else:
        api_status = f"{Colors.GREEN}Configured{Colors.RESET}"
    key_value("API Key", api_status, 1)

    print(f"\n{Colors.BOLD}API & Webhook Security{Colors.RESET}")
    key_value("Bind Address", f"{settings.api_host}:{settings.api_port}", 1)
    key_value("API Auth Required", str(settings.api_auth_required), 1)
    key_value("API Rate Limit/Min", str(settings.api_rate_limit_per_minute), 1)
    if settings.public_base_url:
        key_value("Public Base URL", settings.public_base_url, 1)
    api_tok = settings.api_auth_token.strip()
    if not api_tok:
        tok_status = f"{Colors.RED}Not Set{Colors.RESET}"
    elif api_tok == "replace-with-a-long-random-token":
        tok_status = f"{Colors.YELLOW}Placeholder (replace before deploy){Colors.RESET}"
    else:
        tok_status = f"{Colors.GREEN}Configured ({len(api_tok)} chars){Colors.RESET}"
    key_value("API Auth Token", tok_status, 1)
    key_value("Webhooks Enabled", str(settings.enable_webhooks), 1)
    key_value("Webhook Signature Required", str(settings.webhook_require_signature), 1)
    wh_sec = settings.webhook_secret.strip()
    if not wh_sec:
        wh_status = f"{Colors.RED}Not Set{Colors.RESET}"
    elif wh_sec == "your_webhook_secret_here":
        wh_status = f"{Colors.YELLOW}Placeholder (replace before enabling webhooks){Colors.RESET}"
    else:
        wh_status = f"{Colors.GREEN}Configured{Colors.RESET}"
    key_value("Webhook Secret", wh_status, 1)

    print(f"\n{Colors.BOLD}Storage & Worker{Colors.RESET}")
    key_value("Database URL", settings.database_url, 1)
    key_value("Worker Poll Interval", f"{settings.worker_poll_interval}s", 1)
    key_value("Worker Max Jobs/Cycle", str(settings.worker_max_jobs_per_cycle), 1)
    key_value("Worker Lease", f"{settings.worker_lease_seconds}s", 1)

    print(f"\n{Colors.BOLD}Tracking{Colors.RESET}")
    key_value("Click Tracking", str(settings.enable_click_tracking), 1)
    key_value("Open Tracking", str(settings.enable_open_tracking), 1)

    print(f"\n{Colors.BOLD}Queue{Colors.RESET}")
    key_value("Backend", settings.queue_backend, 1)
    key_value("Max Size", str(settings.max_queue_size), 1)

    print(f"\n{Colors.BOLD}Rate Limiting{Colors.RESET}")
    key_value("Enabled", str(settings.rate_limit_enabled), 1)
    key_value("Per Second", str(settings.rate_limit_per_second), 1)
    key_value("Per Minute", str(settings.rate_limit_per_minute), 1)
    key_value("Per Hour", str(settings.rate_limit_per_hour), 1)

    print(f"\n{Colors.BOLD}Retries{Colors.RESET}")
    key_value("Max Retries", str(settings.max_retries), 1)
    key_value("Delay", f"{settings.retry_delay}s", 1)
    key_value("Backoff", f"{settings.retry_backoff}x", 1)

    print()
    return 0


def cmd_analytics(args):
    """Show analytics dashboard"""
    from .analytics import get_analytics

    print_banner()
    header("Analytics Dashboard")

    try:
        analytics = get_analytics()
        summary = analytics.get_summary()

        # Today
        today = summary['today']
        print(f"\n{Colors.BOLD}Today{Colors.RESET}")
        print(f"  Sent: {Colors.CYAN}{today['total_sent']}{Colors.RESET}  |  "
              f"Delivered: {Colors.GREEN}{today['total_delivered']}{Colors.RESET}  |  "
              f"Opened: {Colors.BLUE}{today['total_opened']}{Colors.RESET}  |  "
              f"Clicked: {Colors.MAGENTA}{today['total_clicked']}{Colors.RESET}")

        # Week
        week = summary['this_week']
        print(f"\n{Colors.BOLD}This Week{Colors.RESET}")
        print(f"  Sent: {Colors.CYAN}{week['total_sent']}{Colors.RESET}  |  "
              f"Delivery Rate: {Colors.GREEN}{week['delivery_rate']:.1f}%{Colors.RESET}  |  "
              f"Open Rate: {Colors.BLUE}{week['open_rate']:.1f}%{Colors.RESET}  |  "
              f"Click Rate: {Colors.MAGENTA}{week['click_rate']:.1f}%{Colors.RESET}")

        # Daily trend
        daily = summary.get('daily_trend', [])
        if daily:
            print(f"\n{Colors.BOLD}7-Day Trend{Colors.RESET}")
            max_sent = max(d.get('sent', 0) for d in daily) or 1
            for day in daily[-7:]:
                date = day.get('date', '')[-5:]  # MM-DD
                sent = day.get('sent', 0)
                bar_len = int((sent / max_sent) * 30)
                bar = "█" * bar_len
                print(f"  {date} {Colors.CYAN}{bar}{Colors.RESET} {sent}")

        print()
        return 0

    except Exception as e:
        error(f"Analytics error: {e}")
        return 1


def cmd_version(args):
    """Show version"""
    from . import __version__, __codename__

    print(f"\n{Colors.BOLD_CYAN}BOB Mailer{Colors.RESET} v{__version__}")
    print(f"{Colors.DIM}Codename: {__codename__}{Colors.RESET}")
    print(f"{Colors.DIM}Philosophy: Nishkaam Karma Yoga{Colors.RESET}")
    print()
    return 0


def cmd_serve(args):
    """Start unified BOB Mailer runtime (API + Worker + Scheduler)"""
    from .supervisor import BOBSupervisor

    setup_logging(args.verbose)
    print_banner()
    header("Starting Unified BOB Mailer Runtime")

    info(f"API Bind: {Colors.BOLD}http://{args.host}:{args.port}{Colors.RESET}")
    info(f"Worker: {Colors.BOLD}{'disabled' if args.no_worker else f'enabled (poll={args.worker_interval}s, max={args.worker_max_jobs})'}{Colors.RESET}")
    info(f"Scheduler: {Colors.BOLD}{'disabled' if args.no_scheduler else f'enabled (tick={args.scheduler_interval}s)'}{Colors.RESET}")
    print()

    try:
        supervisor = BOBSupervisor(
            host=args.host,
            port=args.port,
            enable_worker=not args.no_worker,
            enable_scheduler=not args.no_scheduler,
            worker_poll_interval=args.worker_interval,
            worker_max_jobs_per_cycle=args.worker_max_jobs,
            scheduler_tick_interval=args.scheduler_interval,
            allow_insecure_dev=args.allow_insecure_dev,
        )
        supervisor.start(blocking=True)
        return 0
    except ValueError as exc:
        error(f"Deployment configuration check failed: {exc}")
        return 2
    except Exception as exc:
        error(f"Runtime failed: {exc}")
        return 1


def cmd_api(args):
    """Start API server"""
    from .api import BOBAPIServer

    print_banner()
    header("Starting API Server")

    info(f"Host: {Colors.BOLD}{args.host}{Colors.RESET}")
    info(f"Port: {Colors.BOLD}{args.port}{Colors.RESET}")
    print()

    server = BOBAPIServer(host=args.host, port=args.port)
    server.start(blocking=True)
    return 0


def cmd_scheduler(args):
    """Start autonomous scheduler"""
    from .scheduler import Scheduler

    setup_logging(args.verbose)
    print_banner()

    header("Starting Autonomous Scheduler")

    info(f"Tick Interval: {Colors.BOLD}{args.interval}s{Colors.RESET}")
    print()

    print(f"{Colors.DIM}Autonomous tasks:{Colors.RESET}")
    print("  - Campaign auto-start (every 60s)")
    print("  - Campaign completion check (every 5m)")
    print("  - Job cleanup (every 1h)")
    print("  - Bounce processing (every 5m)")
    print("  - Health monitoring (every 60s)")
    print("  - Stale job recovery (every 2m)")
    print()

    print(f"{Colors.DIM}Press Ctrl+C to stop{Colors.RESET}")
    print()

    scheduler = Scheduler(tick_interval=args.interval)
    scheduler.start(blocking=True)
    return 0


def cmd_audit(args):
    """Show audit log"""
    from .audit import get_audit_logger, AuditAction, AuditSeverity

    header("Audit Log")

    try:
        audit_logger = get_audit_logger()

        # Parse filters
        action = None
        if args.action:
            try:
                action = AuditAction(args.action)
            except ValueError:
                warning(f"Unknown action: {args.action}")

        severity = None
        if args.severity:
            try:
                severity = AuditSeverity(args.severity)
            except ValueError:
                warning(f"Unknown severity: {args.severity}")

        # Query entries
        entries = audit_logger.query(
            action=action,
            component=args.component,
            severity=severity,
            limit=args.limit
        )

        if not entries:
            info("No audit entries found.")
            return 0

        # Display
        print()
        severity_colors = {
            'debug': Colors.DIM,
            'info': Colors.WHITE,
            'warning': Colors.YELLOW,
            'error': Colors.RED,
            'critical': Colors.BOLD_RED
        }

        for entry in entries:
            color = severity_colors.get(entry.severity.value, Colors.WHITE)
            ts = entry.timestamp[:19]  # Trim microseconds
            print(f"  {Colors.DIM}{ts}{Colors.RESET} {color}{entry.severity.value.upper():<8}{Colors.RESET} "
                  f"{Colors.CYAN}{entry.component:<12}{Colors.RESET} {entry.message}")

        print()
        info(f"Showing {len(entries)} entries")

        # Stats summary
        if args.stats:
            stats = audit_logger.get_stats(hours=24)
            print(f"\n{Colors.BOLD}Last 24h Stats{Colors.RESET}")
            print(f"  Total: {stats['total_entries']}")
            for sev, count in stats['by_severity'].items():
                color = severity_colors.get(sev, Colors.WHITE)
                print(f"  {color}{sev}: {count}{Colors.RESET}")

        return 0

    except Exception as e:
        error(f"Audit error: {e}")
        return 1


def cmd_health(args):
    """Show system health"""
    from .health import get_health_monitor, HealthStatus

    header("System Health")

    try:
        monitor = get_health_monitor()

        if args.detailed:
            health = monitor.check_health(detailed=True)
        else:
            health = monitor.check_health(detailed=False)

        # Status with color
        status_colors = {
            'healthy': (Colors.BOLD_GREEN, "✓"),
            'degraded': (Colors.BOLD_YELLOW, "⚠"),
            'unhealthy': (Colors.BOLD_RED, "✗")
        }
        color, icon = status_colors.get(health.status.value, (Colors.WHITE, "•"))

        print(f"\n  Status: {color}{icon} {health.status.value.upper()}{Colors.RESET}")
        print()

        # Uptime
        key_value("Uptime", f"{monitor.uptime:.1f}s", 1)
        print()

        # Components (list of ComponentHealth objects)
        print(f"  {Colors.BOLD}Components{Colors.RESET}")
        for component in health.components:
            is_healthy = component.status == HealthStatus.HEALTHY
            comp_color = Colors.GREEN if is_healthy else Colors.RED
            comp_icon = "✓" if is_healthy else "✗"
            latency = f" ({component.latency_ms:.1f}ms)" if component.latency_ms else ""
            print(f"    {comp_color}{comp_icon}{Colors.RESET} {component.name}{latency}")
            if component.message and not is_healthy:
                print(f"      {Colors.DIM}{component.message}{Colors.RESET}")

        print()
        return 0 if health.status.value == 'healthy' else 1

    except Exception as e:
        error(f"Health check failed: {e}")
        return 1


# =============================================================================
# Campaign Commands (v3.0.0)
# =============================================================================

def cmd_campaign(args):
    """Campaign management commands"""
    from .campaigns import get_campaign_manager, CampaignStatus, VariantType

    manager = get_campaign_manager()

    if args.action == 'list':
        header("Campaigns")

        status_filter = None
        if args.status:
            try:
                status_filter = CampaignStatus(args.status)
            except ValueError:
                warning(f"Unknown status: {args.status}")

        campaigns = manager.list(status=status_filter, limit=args.limit or 20)

        if not campaigns:
            info("No campaigns found.")
            return 0

        print()
        status_colors = {
            'draft': Colors.DIM,
            'scheduled': Colors.BLUE,
            'running': Colors.CYAN,
            'paused': Colors.YELLOW,
            'completed': Colors.GREEN,
            'cancelled': Colors.RED
        }

        for c in campaigns:
            color = status_colors.get(c.status.value, Colors.WHITE)
            recipients_count = len(c.recipients) if c.recipients else 0
            print(f"  {Colors.BOLD}{c.id[:8]}{Colors.RESET} {c.name}")
            print(f"    Status: {color}{c.status.value}{Colors.RESET}  |  Recipients: {recipients_count}")
            print(f"    Subject: {c.subject[:50]}{'...' if len(c.subject) > 50 else ''}")
            print()

        info(f"Total: {len(campaigns)} campaigns")
        return 0

    elif args.action == 'create':
        if not args.name or not args.subject:
            error("--name and --subject are required for create")
            return 1

        header("Create Campaign")

        # Parse recipients from comma-separated string
        recipients = []
        if args.recipients:
            recipients = [e.strip() for e in args.recipients.split(',')]

        html_content = args.html or f"<p>{html_utils.escape(args.text or 'Campaign content here')}</p>"

        try:
            campaign = manager.create(
                name=args.name,
                subject=args.subject,
                html_content=html_content,
                text_content=args.text,
                recipients=recipients
            )
        except Exception as e:
            error(f"Failed to create campaign: {e}")
            return 1

        success("Campaign created!")
        key_value("ID", campaign.id)
        key_value("Name", campaign.name)
        key_value("Status", campaign.status.value)
        key_value("Recipients", str(len(campaign.recipients)))
        return 0

    elif args.action == 'show':
        if not args.campaign_id:
            error("Campaign ID required")
            return 1

        campaign = manager.get(args.campaign_id)
        if not campaign:
            error(f"Campaign not found: {args.campaign_id}")
            return 1

        header(f"Campaign: {campaign.name}")

        status_colors = {
            'draft': Colors.DIM,
            'scheduled': Colors.BLUE,
            'running': Colors.CYAN,
            'paused': Colors.YELLOW,
            'completed': Colors.GREEN,
            'cancelled': Colors.RED
        }
        color = status_colors.get(campaign.status.value, Colors.WHITE)

        print()
        key_value("ID", campaign.id, 1)
        key_value("Status", f"{color}{campaign.status.value}{Colors.RESET}", 1)
        key_value("Subject", campaign.subject, 1)
        key_value("Recipients", str(len(campaign.recipients) if campaign.recipients else 0), 1)

        if campaign.variants:
            print(f"\n  {Colors.BOLD}A/B Variants{Colors.RESET}")
            for v in campaign.variants:
                print(f"    - {v.name}: {v.type.value}")

        print(f"\n  {Colors.BOLD}Metrics{Colors.RESET}")
        key_value("Sent", str(campaign.total_sent), 2)
        key_value("Delivered", str(campaign.total_delivered), 2)
        key_value("Opened", str(campaign.total_opened), 2)
        key_value("Clicked", str(campaign.total_clicked), 2)

        print()
        return 0

    elif args.action == 'start':
        if not args.campaign_id:
            error("Campaign ID required")
            return 1

        header("Starting Campaign")
        info(f"Campaign: {args.campaign_id}")

        try:
            campaign = manager.start(args.campaign_id)
            if not campaign:
                error(f"Campaign not found: {args.campaign_id}")
                return 1
            success("Campaign started!")
            key_value("Status", campaign.status.value)
            key_value("Started At", campaign.started_at)
            return 0
        except Exception as e:
            error(f"Failed to start: {e}")
            return 1

    elif args.action == 'pause':
        if not args.campaign_id:
            error("Campaign ID required")
            return 1

        try:
            campaign = manager.pause(args.campaign_id)
            if not campaign:
                error(f"Campaign not found: {args.campaign_id}")
                return 1
            success("Campaign paused")
            return 0
        except Exception as e:
            error(f"Failed to pause: {e}")
            return 1

    elif args.action == 'resume':
        if not args.campaign_id:
            error("Campaign ID required")
            return 1

        try:
            campaign = manager.resume(args.campaign_id)
            if not campaign:
                error(f"Campaign not found: {args.campaign_id}")
                return 1
            success("Campaign resumed")
            return 0
        except Exception as e:
            error(f"Failed to resume: {e}")
            return 1

    elif args.action == 'delete':
        if not args.campaign_id:
            error("Campaign ID required")
            return 1

        try:
            if not manager.delete(args.campaign_id):
                error(f"Campaign not found: {args.campaign_id}")
                return 1
            success("Campaign deleted")
            return 0
        except Exception as e:
            error(f"Failed to delete: {e}")
            return 1

    elif args.action == 'add-recipient':
        if not args.campaign_id or not args.email:
            error("Campaign ID and --email are required")
            return 1

        try:
            campaign = manager.get(args.campaign_id)
            if not campaign:
                error(f"Campaign not found: {args.campaign_id}")
                return 1

            manager.add_recipient(args.campaign_id, args.email)

            success(f"Added recipient: {args.email}")
            return 0
        except Exception as e:
            error(f"Failed to add recipient: {e}")
            return 1

    elif args.action == 'add-variant':
        if not args.campaign_id or not args.variant_name or not args.variant_type or not args.variant_value:
            error("Campaign ID, --variant-name, --variant-type, and --variant-value are required")
            return 1

        try:
            variant_type = VariantType(args.variant_type)
        except ValueError:
            error("Invalid variant type. Use: subject, content, sender, send_time")
            return 1

        try:
            variant = manager.add_variant(
                args.campaign_id,
                name=args.variant_name,
                variant_type=variant_type,
                value=args.variant_value
            )
            if not variant:
                error(f"Campaign not found: {args.campaign_id}")
                return 1
            success(f"Added variant: {args.variant_name}")
            key_value("Type", variant.type.value)
            return 0
        except Exception as e:
            error(f"Failed to add variant: {e}")
            return 1

    else:
        error(f"Unknown action: {args.action}")
        return 1


# =============================================================================
# Main Entry Point
# =============================================================================

def setup_logging(verbose: bool = False):
    """Configure logging"""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format=f'{Colors.DIM}%(asctime)s{Colors.RESET} %(levelname)s %(message)s',
        datefmt='%H:%M:%S'
    )


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        prog='bob-mailer',
        description=f'{Colors.BOLD}BOB Mailer{Colors.RESET} - Break Ordinary Boundaries',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
{Colors.DIM}Examples:{Colors.RESET}
  bob-mailer serve                   Start unified API + Worker + Scheduler
  bob-mailer test --to you@dom.com   Send controlled test email
  bob-mailer send --to user@example.com --subject "Hi" --html "<p>Hello</p>"
  bob-mailer enqueue --to user@example.com --subject "Hi" --priority high
  bob-mailer worker                  Start background worker only
  bob-mailer stats                   Show statistics
  bob-mailer analytics               Show analytics dashboard

{Colors.DIM}Documentation:{Colors.RESET}
  https://github.com/MirchiBada/BOB-Mailer
"""
    )
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')
    parser.add_argument('--no-color', action='store_true', help='Disable colors')
    parser.add_argument('--version', action='store_true', help='Show version')

    subparsers = parser.add_subparsers(dest='command', metavar='COMMAND')

    # send
    p = subparsers.add_parser('send', help='Send email immediately')
    p.add_argument('--to', '-t', required=True, help='Recipient email')
    p.add_argument('--subject', '-s', required=True, help='Subject line')
    p.add_argument('--html', help='HTML body')
    p.add_argument('--text', help='Plain text body')
    p.add_argument('--from-email', help='Override sender email')
    p.add_argument('--from-name', help='Override sender name')
    p.add_argument('--no-tracking', action='store_true', help='Disable tracking')

    # enqueue
    p = subparsers.add_parser('enqueue', help='Add email to queue')
    p.add_argument('--to', '-t', required=True, help='Recipient email')
    p.add_argument('--subject', '-s', required=True, help='Subject line')
    p.add_argument('--html', help='HTML body')
    p.add_argument('--text', help='Plain text body')
    p.add_argument('--priority', '-p', choices=['critical', 'high', 'normal', 'low', 'bulk'],
                   default='normal', help='Job priority')

    # serve (unified one-command runtime)
    p = subparsers.add_parser('serve', help='Start unified runtime (API + Worker + Scheduler)')
    p.add_argument('--host', '-H', default=settings.api_host, help='Host to bind')
    p.add_argument('--port', '-p', type=int, default=settings.api_port, help='Port to listen on')
    p.add_argument('--worker-interval', type=float, default=settings.worker_poll_interval,
                   help='Worker poll interval (seconds)')
    p.add_argument('--worker-max-jobs', type=int, default=settings.worker_max_jobs_per_cycle,
                   help='Worker max jobs per cycle')
    p.add_argument('--scheduler-interval', type=float, default=float(settings.scheduler_check_interval),
                   help='Scheduler tick interval (seconds)')
    p.add_argument('--no-worker', action='store_true', help='Disable background worker')
    p.add_argument('--no-scheduler', action='store_true', help='Disable autonomous scheduler')
    p.add_argument('--allow-insecure-dev', action='store_true',
                   help='Bypass production secret guardrails (local dev only)')

    # worker
    p = subparsers.add_parser('worker', help='Start queue worker')
    p.add_argument('--interval', '-i', type=float, default=settings.worker_poll_interval,
                   help='Poll interval (seconds)')
    p.add_argument('--max-jobs', '-m', type=int, default=settings.worker_max_jobs_per_cycle,
                   help='Max jobs per cycle')

    # stats
    subparsers.add_parser('stats', help='Show queue statistics')

    # analytics
    subparsers.add_parser('analytics', help='Show analytics dashboard')

    # status
    p = subparsers.add_parser('status', help='Check job status')
    p.add_argument('job_id', help='Job ID')

    # list
    p = subparsers.add_parser('list', help='List jobs')
    p.add_argument('--status', help='Filter by status')
    p.add_argument('--limit', '-l', type=int, default=20, help='Max jobs to show')

    # cancel
    p = subparsers.add_parser('cancel', help='Cancel a job')
    p.add_argument('job_id', help='Job ID')

    # dlq (dead-letter queue)
    p = subparsers.add_parser('dlq', help='Inspect or replay dead-letter (failed) jobs')
    p.add_argument('action', choices=['list', 'replay'], help='DLQ action')
    p.add_argument('job_id', nargs='?', help='Job ID (required for replay)')
    p.add_argument('--limit', '-l', type=int, default=50, help='Max failed jobs to show')

    # mcp (Model Context Protocol stdio server)
    subparsers.add_parser('mcp', help='Start zero-dependency MCP stdio server for AI agents')

    # artifact (immutable Template Artifact v1 registry)
    p = subparsers.add_parser('artifact', help='Manage immutable Template Artifact v1 revisions')
    p.add_argument('action', choices=['list', 'show', 'publish'], help='Artifact action')
    p.add_argument('artifact_id', nargs='?', help='Artifact ID (for show)')
    p.add_argument('--revision', type=int, help='Artifact revision (for show)')
    p.add_argument('--file', '-f', help='Path to artifact JSON file (for publish)')
    p.add_argument('--limit', '-l', type=int, default=50, help='Max artifacts to list')

    # backup
    p = subparsers.add_parser('backup', help='Create a consistent hot SQLite backup')
    p.add_argument('--output', '-o', required=True, help='Destination SQLite backup file path')

    # cleanup
    p = subparsers.add_parser('cleanup', help='Delete old jobs')
    p.add_argument('--days', '-d', type=int, default=30, help='Delete jobs older than N days')

    # test
    p = subparsers.add_parser('test', help='Send test email')
    p.add_argument('--to', '-t', required=True, help='Approved test recipient')

    # config
    subparsers.add_parser('config', help='Show configuration')

    # version
    subparsers.add_parser('version', help='Show version')

    # api
    p = subparsers.add_parser('api', help='Start REST API server')
    p.add_argument('--host', '-H', default=settings.api_host, help='Host to bind')
    p.add_argument('--port', '-p', type=int, default=settings.api_port, help='Port to listen on')

    # health
    p = subparsers.add_parser('health', help='Show system health')
    p.add_argument('--detailed', '-d', action='store_true', help='Show detailed health info')

    # scheduler (v3.0.0)
    p = subparsers.add_parser('scheduler', help='Start autonomous scheduler')
    p.add_argument('--interval', '-i', type=float, default=10.0, help='Tick interval (seconds)')

    # audit (v3.0.0)
    p = subparsers.add_parser('audit', help='Show audit log')
    p.add_argument('--action', '-a', help='Filter by action (e.g., email.sent)')
    p.add_argument('--component', '-c', help='Filter by component')
    p.add_argument('--severity', '-s', help='Filter by severity (debug/info/warning/error/critical)')
    p.add_argument('--limit', '-l', type=int, default=50, help='Max entries to show')
    p.add_argument('--stats', action='store_true', help='Show stats summary')

    # campaign (v3.0.0)
    p = subparsers.add_parser('campaign', help='Manage campaigns')
    p.add_argument('action', choices=['list', 'create', 'show', 'start', 'pause', 'resume', 'delete', 'add-recipient', 'add-variant'],
                   help='Campaign action')
    p.add_argument('campaign_id', nargs='?', help='Campaign ID (for show/start/pause/resume/delete)')
    p.add_argument('--name', '-n', help='Campaign name (for create)')
    p.add_argument('--subject', '-s', help='Email subject (for create)')
    p.add_argument('--html', help='HTML content (for create)')
    p.add_argument('--text', help='Plain text content (for create)')
    p.add_argument('--recipients', '-r', help='Comma-separated recipient emails (for create)')
    p.add_argument('--status', help='Filter by status (for list)')
    p.add_argument('--limit', '-l', type=int, help='Max items to show (for list)')
    p.add_argument('--email', '-e', help='Email address (for add-recipient)')
    p.add_argument('--variant-name', help='Variant name (for add-variant)')
    p.add_argument('--variant-type', choices=['subject', 'content', 'sender', 'send_time'], help='Variant type')
    p.add_argument('--variant-value', help='Variant value')

    args = parser.parse_args()

    # Handle flags
    if args.no_color:
        Colors.disable()

    if args.verbose:
        setup_logging(True)

    if args.version:
        return cmd_version(args)

    if args.command is None:
        print_banner()
        parser.print_help()
        return 0

    # Route to handler
    handlers = {
        'serve': cmd_serve,
        'send': cmd_send,
        'enqueue': cmd_enqueue,
        'worker': cmd_worker,
        'stats': cmd_stats,
        'analytics': cmd_analytics,
        'status': cmd_status,
        'list': cmd_list,
        'cancel': cmd_cancel,
        'dlq': cmd_dlq,
        'mcp': cmd_mcp,
        'artifact': cmd_artifact,
        'backup': cmd_backup,
        'cleanup': cmd_cleanup,
        'test': cmd_test,
        'config': cmd_config,
        'version': cmd_version,
        'api': cmd_api,
        'health': cmd_health,
        'scheduler': cmd_scheduler,
        'audit': cmd_audit,
        'campaign': cmd_campaign,
    }

    handler = handlers.get(args.command)
    if handler:
        try:
            return handler(args)
        except KeyboardInterrupt:
            print(f"\n{Colors.DIM}Interrupted{Colors.RESET}")
            return 130
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())
