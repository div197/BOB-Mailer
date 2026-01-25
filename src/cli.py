"""
BOB Mailer - CLI
Break Ordinary Boundaries

Command-line interface for BOB Mailer
"""

import argparse
import json
import sys
import logging
from datetime import datetime

from .config import settings
from .sender import ZeptoMailer
from .queue import get_queue, JobPriority
from .worker import Worker
from .database import get_database, JobStatus


def setup_logging(verbose: bool = False):
    """Configure logging"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def print_banner():
    """Print BOB Mailer banner"""
    print("""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║     ██████╗  ██████╗ ██████╗     ███╗   ███╗ █████╗ ██╗██╗   ║
║     ██╔══██╗██╔═══██╗██╔══██╗    ████╗ ████║██╔══██╗██║██║   ║
║     ██████╔╝██║   ██║██████╔╝    ██╔████╔██║███████║██║██║   ║
║     ██╔══██╗██║   ██║██╔══██╗    ██║╚██╔╝██║██╔══██║██║██║   ║
║     ██████╔╝╚██████╔╝██████╔╝    ██║ ╚═╝ ██║██║  ██║██║███████╗
║     ╚═════╝  ╚═════╝ ╚═════╝     ╚═╝     ╚═╝╚═╝  ╚═╝╚═╝╚══════╝
║                                                              ║
║               Break Ordinary Boundaries                      ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """)


def cmd_send(args):
    """Send a single email"""
    try:
        mailer = ZeptoMailer()

        result = mailer.send(
            to=args.to,
            subject=args.subject,
            html=args.html or f"<p>{args.text or 'Hello from BOB Mailer!'}</p>",
            text=args.text,
            from_email=args.from_email,
            from_name=args.from_name,
            track_clicks=not args.no_tracking,
            track_opens=not args.no_tracking
        )

        if result['success']:
            print(f"Email sent successfully!")
            print(f"Request ID: {result.get('request_id', 'N/A')}")
            return 0
        else:
            print(f"Failed to send email: {result['message']}")
            return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_enqueue(args):
    """Add email to queue"""
    try:
        queue = get_queue()

        # Determine priority
        priority_map = {
            'critical': JobPriority.CRITICAL.value,
            'high': JobPriority.HIGH.value,
            'normal': JobPriority.NORMAL.value,
            'low': JobPriority.LOW.value,
            'bulk': JobPriority.BULK.value
        }
        priority = priority_map.get(args.priority, JobPriority.NORMAL.value)

        job = queue.enqueue(
            to=args.to,
            subject=args.subject,
            html=args.html or f"<p>{args.text or 'Hello from BOB Mailer!'}</p>",
            text=args.text,
            priority=priority
        )

        print(f"Email queued successfully!")
        print(f"Job ID: {job.id}")
        print(f"Priority: {args.priority}")
        return 0

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_worker(args):
    """Start the worker"""
    setup_logging(args.verbose)

    print_banner()
    print(f"Starting worker...")
    print(f"Poll interval: {args.interval}s")
    print(f"Max jobs per cycle: {args.max_jobs}")
    print()

    worker = Worker(
        poll_interval=args.interval,
        max_jobs_per_cycle=args.max_jobs
    )
    worker.start()
    return 0


def cmd_stats(args):
    """Show queue statistics"""
    queue = get_queue()
    stats = queue.stats()

    print("\nQueue Statistics")
    print("=" * 40)
    print(f"Total Jobs:     {stats.get('total_jobs', 0)}")
    print()
    print("By Status:")
    for status, count in stats.get('by_status', {}).items():
        print(f"  {status:12} {count}")
    print()
    print(f"Today Created:  {stats.get('today_created', 0)}")
    print(f"Last Hour Done: {stats.get('last_hour_completed', 0)}")

    return 0


def cmd_status(args):
    """Check job status"""
    queue = get_queue()
    job = queue.get_job(args.job_id)

    if not job:
        print(f"Job not found: {args.job_id}")
        return 1

    print(f"\nJob: {job.id}")
    print("=" * 50)
    print(f"Status:     {job.status}")
    print(f"To:         {', '.join(job.to)}")
    print(f"Subject:    {job.subject}")
    print(f"Priority:   {job.priority}")
    print(f"Retries:    {job.retries}/{job.max_retries}")
    print(f"Created:    {job.created_at}")
    if job.scheduled_at:
        print(f"Scheduled:  {job.scheduled_at}")
    if job.started_at:
        print(f"Started:    {job.started_at}")
    if job.completed_at:
        print(f"Completed:  {job.completed_at}")
    if job.request_id:
        print(f"Request ID: {job.request_id}")
    if job.error:
        print(f"Error:      {job.error}")

    return 0


def cmd_list(args):
    """List jobs"""
    queue = get_queue()
    jobs = queue.get_jobs(status=args.status, limit=args.limit)

    if not jobs:
        print("No jobs found.")
        return 0

    print(f"\n{'ID':<10} {'Status':<12} {'To':<30} {'Subject':<30}")
    print("=" * 85)

    for job in jobs:
        to_str = ', '.join(job.to)[:28] + '..' if len(', '.join(job.to)) > 30 else ', '.join(job.to)
        subject = job.subject[:28] + '..' if len(job.subject) > 30 else job.subject
        print(f"{job.id[:8]:<10} {job.status:<12} {to_str:<30} {subject:<30}")

    print(f"\nTotal: {len(jobs)} jobs")
    return 0


def cmd_cancel(args):
    """Cancel a job"""
    queue = get_queue()

    if queue.cancel(args.job_id):
        print(f"Job {args.job_id} cancelled.")
        return 0
    else:
        print(f"Could not cancel job {args.job_id} (not found or already processed)")
        return 1


def cmd_cleanup(args):
    """Cleanup old jobs"""
    queue = get_queue()
    count = queue.cleanup(days=args.days)
    print(f"Deleted {count} old jobs.")
    return 0


def cmd_test(args):
    """Send test email"""
    try:
        mailer = ZeptoMailer()

        print(f"Configuration:")
        print(f"  API URL: {mailer.api_url}")
        print(f"  From: {mailer.from_name} <{mailer.from_email}>")
        print()
        print(f"Sending test email to {args.to}...")

        result = mailer.send(
            to=args.to,
            subject="BOB Mailer Test - Break Ordinary Boundaries!",
            html="""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                <h1 style="color: #1e40af;">BOB Mailer Test</h1>
                <p>This is a test email from BOB Mailer - Break Ordinary Boundaries!</p>
                <div style="background: #f3f4f6; padding: 20px; border-radius: 8px; margin: 20px 0;">
                    <p><strong>Timestamp:</strong> """ + datetime.utcnow().isoformat() + """</p>
                </div>
                <p style="color: #6b7280; font-size: 14px;">
                    Dedicated to: Surendra Singh Chouhan<br>
                    Philosophy: Nishkaam Karma Yoga
                </p>
            </div>
            """,
            track_clicks=True,
            track_opens=True,
            client_reference="bob-cli-test"
        )

        print()
        if result['success']:
            print(f"SUCCESS!")
            print(f"Request ID: {result.get('request_id', 'N/A')}")
            return 0
        else:
            print(f"FAILED: {result['message']}")
            return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_config(args):
    """Show configuration"""
    print("\nBOB Mailer Configuration")
    print("=" * 50)
    print(f"App Name:        {settings.app_name}")
    print(f"Environment:     {settings.app_env}")
    print(f"Debug:           {settings.debug}")
    print(f"Log Level:       {settings.log_level}")
    print()
    print("ZeptoMail:")
    print(f"  API URL:       {settings.zepomail_api_url}")
    print(f"  From Email:    {settings.zepomail_from_email}")
    print(f"  From Name:     {settings.zepomail_from_name}")
    print(f"  API Key Set:   {'Yes' if settings.zepomail_api_key else 'No'}")
    print()
    print("Tracking:")
    print(f"  Click:         {settings.enable_click_tracking}")
    print(f"  Open:          {settings.enable_open_tracking}")
    print()
    print("Queue:")
    print(f"  Backend:       {settings.queue_backend}")
    print(f"  Max Size:      {settings.max_queue_size}")
    print()
    print("Rate Limiting:")
    print(f"  Enabled:       {settings.rate_limit_enabled}")
    print(f"  Per Second:    {settings.rate_limit_per_second}")
    print(f"  Per Minute:    {settings.rate_limit_per_minute}")
    print(f"  Per Hour:      {settings.rate_limit_per_hour}")

    return 0


def main():
    """Main CLI entrypoint"""
    parser = argparse.ArgumentParser(
        description="BOB Mailer - Break Ordinary Boundaries",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # send command
    send_parser = subparsers.add_parser('send', help='Send email immediately')
    send_parser.add_argument('--to', required=True, help='Recipient email')
    send_parser.add_argument('--subject', required=True, help='Email subject')
    send_parser.add_argument('--html', help='HTML body')
    send_parser.add_argument('--text', help='Plain text body')
    send_parser.add_argument('--from-email', help='Override sender email')
    send_parser.add_argument('--from-name', help='Override sender name')
    send_parser.add_argument('--no-tracking', action='store_true', help='Disable tracking')

    # enqueue command
    enqueue_parser = subparsers.add_parser('enqueue', help='Add email to queue')
    enqueue_parser.add_argument('--to', required=True, help='Recipient email')
    enqueue_parser.add_argument('--subject', required=True, help='Email subject')
    enqueue_parser.add_argument('--html', help='HTML body')
    enqueue_parser.add_argument('--text', help='Plain text body')
    enqueue_parser.add_argument('--priority', choices=['critical', 'high', 'normal', 'low', 'bulk'],
                                 default='normal', help='Job priority')

    # worker command
    worker_parser = subparsers.add_parser('worker', help='Start queue worker')
    worker_parser.add_argument('--interval', type=float, default=1.0, help='Poll interval (seconds)')
    worker_parser.add_argument('--max-jobs', type=int, default=10, help='Max jobs per cycle')

    # stats command
    subparsers.add_parser('stats', help='Show queue statistics')

    # status command
    status_parser = subparsers.add_parser('status', help='Check job status')
    status_parser.add_argument('job_id', help='Job ID')

    # list command
    list_parser = subparsers.add_parser('list', help='List jobs')
    list_parser.add_argument('--status', help='Filter by status')
    list_parser.add_argument('--limit', type=int, default=20, help='Max jobs to show')

    # cancel command
    cancel_parser = subparsers.add_parser('cancel', help='Cancel a job')
    cancel_parser.add_argument('job_id', help='Job ID')

    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Delete old jobs')
    cleanup_parser.add_argument('--days', type=int, default=30, help='Delete jobs older than N days')

    # test command
    test_parser = subparsers.add_parser('test', help='Send test email')
    test_parser.add_argument('--to', default='recipient@example.com', help='Test recipient')

    # config command
    subparsers.add_parser('config', help='Show configuration')

    args = parser.parse_args()

    if args.verbose:
        setup_logging(True)

    if args.command is None:
        print_banner()
        parser.print_help()
        return 0

    # Route to command handler
    commands = {
        'send': cmd_send,
        'enqueue': cmd_enqueue,
        'worker': cmd_worker,
        'stats': cmd_stats,
        'status': cmd_status,
        'list': cmd_list,
        'cancel': cmd_cancel,
        'cleanup': cmd_cleanup,
        'test': cmd_test,
        'config': cmd_config,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())
