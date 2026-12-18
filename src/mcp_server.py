"""
BOB Mailer - Zero-Dependency Model Context Protocol (MCP) Stdio Server
Break Ordinary Boundaries

Exposes safe, policy-bounded transactional email operations to AI agents over
JSON-RPC 2.0 stdin/stdout without adding external runtime dependencies.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from .version import __version__

MCP_PROTOCOL_VERSION = "2024-11-05"


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "bob_health_check",
        "description": "Check BOB Mailer component health (database, provider config, queue, rate limiter, templates) without sending email.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "detailed": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_queue_stats",
        "description": "Return durable email queue counts by status, today's volume, and last-hour submissions.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "bob_enqueue_email",
        "description": "Validate, sanitize, and persist an email job into the durable SQLite queue with optional Idempotency-Key deduplication and immutable Template Artifact v1 provenance.",
        "inputSchema": {
            "type": "object",
            "required": ["to", "subject"],
            "properties": {
                "to": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "subject": {"type": "string", "minLength": 1},
                "html": {"type": "string"},
                "text": {"type": "string"},
                "reply_to": {"type": "string"},
                "priority": {"type": "integer", "minimum": 1, "maximum": 9, "default": 5},
                "client_reference": {"type": "string"},
                "idempotency_key": {"type": "string", "maxLength": 128},
                "template_artifact_id": {"type": "string"},
                "template_artifact_revision": {"type": "integer", "minimum": 1},
                "template_artifact_sha256": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_get_job",
        "description": "Inspect one email job's durable state, provider request_id, artifact provenance, and ordered lifecycle timeline events.",
        "inputSchema": {
            "type": "object",
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "string", "minLength": 1},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_list_dlq",
        "description": "List permanently failed (dead-letter) email jobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_replay_dlq",
        "description": "Replay one permanently failed dead-letter job back into the pending queue.",
        "inputSchema": {
            "type": "object",
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "string", "minLength": 1},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_list_artifacts",
        "description": "List published immutable Template Artifact v1 revisions stored in the local registry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "bob_webhook_outbox_stats",
        "description": "Return durable webhook callback outbox counts (pending, succeeded, dead_letter, total).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


class BOBMCPServer:
    """JSON-RPC 2.0 MCP server operating directly over BOB Mailer's durable core."""

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Process one JSON-RPC 2.0 message and return a response dict (or None for notifications)."""
        if not isinstance(message, dict):
            return self._error(None, -32600, "Invalid Request")

        req_id = message.get("id")
        method = message.get("method")
        params = message.get("params") or {}

        # Notifications have no id and expect no reply.
        if req_id is None and isinstance(method, str) and method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "bob-mailer", "version": __version__},
                },
            )
        if method == "ping":
            return self._result(req_id, {})
        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})
        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            payload = self._dispatch_tool(str(name), arguments)
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, default=str),
                        }
                    ],
                    "isError": False,
                },
            )
        except Exception as exc:
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps({"error": str(exc)}),
                        }
                    ],
                    "isError": True,
                },
            )

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "bob_health_check":
            from .health import get_health_monitor

            report = get_health_monitor().check_health(detailed=bool(args.get("detailed", False)))
            return report.to_dict()

        if name == "bob_queue_stats":
            from .queue import get_queue

            return get_queue().stats()

        if name == "bob_enqueue_email":
            import html as html_lib
            from .queue import get_queue

            queue = get_queue()
            text = args.get("text")
            html_body = args.get("html") or (f"<p>{html_lib.escape(str(text))}</p>" if text else "")
            job = queue.enqueue(
                to=args["to"],
                subject=args["subject"],
                html=html_body,
                text=text,
                reply_to=args.get("reply_to"),
                priority=int(args.get("priority", 5)),
                client_reference=args.get("client_reference"),
                idempotency_key=args.get("idempotency_key"),
                template_artifact_id=args.get("template_artifact_id"),
                template_artifact_revision=args.get("template_artifact_revision"),
                template_artifact_sha256=args.get("template_artifact_sha256"),
            )
            return {
                "job_id": job.id,
                "status": job.status,
                "idempotent_replayed": bool(getattr(job, "_idempotent_replayed", False)),
                "template_artifact_id": job.template_artifact_id,
                "template_artifact_revision": job.template_artifact_revision,
                "template_artifact_sha256": job.template_artifact_sha256,
            }

        if name == "bob_get_job":
            from .queue import get_queue

            queue = get_queue()
            job = queue.get_job(args["job_id"])
            if not job:
                raise ValueError(f"Job not found: {args['job_id']}")
            events = queue.get_job_events(job.id)
            return {
                "id": job.id,
                "to": job.to,
                "subject": job.subject,
                "status": job.status,
                "retries": job.retries,
                "max_retries": job.max_retries,
                "request_id": job.request_id,
                "error": job.error,
                "created_at": job.created_at,
                "submitted_at": job.submitted_at,
                "template_artifact_id": job.template_artifact_id,
                "template_artifact_revision": job.template_artifact_revision,
                "template_artifact_sha256": job.template_artifact_sha256,
                "events": [
                    {
                        "event_type": e.event_type,
                        "timestamp": e.timestamp,
                        "recipient": e.recipient,
                        "metadata": e.metadata or {},
                    }
                    for e in events
                ],
            }

        if name == "bob_list_dlq":
            from .queue import get_queue

            limit = max(1, min(200, int(args.get("limit", 50))))
            jobs = get_queue().list_dead_letter(limit=limit)
            return {
                "total": len(jobs),
                "jobs": [
                    {
                        "id": j.id,
                        "to": j.to,
                        "subject": j.subject,
                        "retries": j.retries,
                        "error": j.error,
                    }
                    for j in jobs
                ],
            }

        if name == "bob_replay_dlq":
            from .queue import get_queue

            job = get_queue().replay_dead_letter(args["job_id"])
            if not job:
                raise ValueError(f"Job not found: {args['job_id']}")
            return {"job_id": job.id, "status": job.status, "retries": job.retries}

        if name == "bob_list_artifacts":
            from .database import get_artifact_repository

            limit = max(1, min(200, int(args.get("limit", 50))))
            items = get_artifact_repository().list_artifacts(limit=limit)
            return {"total": len(items), "artifacts": items}

        if name == "bob_webhook_outbox_stats":
            from .webhooks import get_webhook_handler

            return get_webhook_handler().get_outbox_stats()

        raise ValueError(f"Unknown MCP tool: {name}")

    @staticmethod
    def _result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    def run_stdio(self) -> int:
        """Serve newline-delimited JSON-RPC 2.0 MCP requests over stdin/stdout."""
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                resp = self._error(None, -32700, "Parse error")
            else:
                resp = self.handle_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, default=str) + "\n")
                sys.stdout.flush()
        return 0


__all__ = ["BOBMCPServer", "MCP_PROTOCOL_VERSION", "TOOL_DEFINITIONS"]
