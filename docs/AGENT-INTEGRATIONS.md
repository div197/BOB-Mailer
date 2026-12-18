# Coding-Agent & MCP Client Integrations

**BOB Mailer** ships three native agent interfaces out of the box — with **zero additional dependencies**:

1. **MCP Stdio Server (`bob-mailer mcp`)**: 8 JSON-RPC 2.0 operational tools over clean stdio (manifest in [`server.json`](../server.json)).
2. **Portable Agent Skill (`skills/bob-mailer-operator/SKILL.md`)**: Teaches AI agents the `Submitted != Delivered` truth boundary, deterministic `Idempotency-Key` usage, DLQ triage protocol, and zero-secret rules.
3. **OpenAPI 3.1 Contract (`docs/openapi.json` & live `GET /api/openapi.json`)**: All 26 authenticated & public routes for HTTP agents and SDK code generation.

---

## 1. Install the Agent Skill

Copy or symlink `skills/bob-mailer-operator` into your agent host's skills directory (or install via a skills CLI):

```bash
# Example: Claude Code / Codex / Antigravity / Cursor user skills directory
git clone https://github.com/div197/BOB-Mailer.git
cp -R BOB-Mailer/skills/bob-mailer-operator ~/.agents/skills/bob-mailer-operator
```

---

## 2. Connect the MCP Server (`bob-mailer mcp`)

First ensure the environment is synced once:

```bash
cd /path/to/BOB-Mailer
uv sync
```

### Antigravity / Cursor / Windsurf / Claude Desktop (`mcp_config.json`)

```json
{
  "mcpServers": {
    "bob-mailer": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/path/to/BOB-Mailer",
        "--frozen",
        "bob-mailer",
        "mcp"
      ],
      "env": {
        "DATABASE_URL": "sqlite:////path/to/BOB-Mailer/bob_mailer.db"
      }
    }
  }
}
```

### Claude Code CLI

```bash
claude mcp add --scope user bob-mailer -- \
  uv run --directory /path/to/BOB-Mailer --frozen bob-mailer mcp
```

### OpenAI Codex CLI (`~/.codex/config.toml`)

```toml
[mcp_servers.bob-mailer]
command = "uv"
args = ["run", "--directory", "/path/to/BOB-Mailer", "--frozen", "bob-mailer", "mcp"]
```

### Gemini CLI (`~/.gemini/settings.json`)

```json
{
  "mcpServers": {
    "bob-mailer": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/BOB-Mailer", "--frozen", "bob-mailer", "mcp"]
    }
  }
}
```

### Docker Container Exec (Connecting to a Running `bob-mailer` Container)

When BOB Mailer runs in Docker/OrbStack with its persistent `/data/bob_mailer.db` volume, agents can attach directly into the running container over stdio:

```json
{
  "mcpServers": {
    "bob-mailer": {
      "command": "docker",
      "args": ["exec", "-i", "bob-mailer", "bob-mailer", "mcp"]
    }
  }
}
```

---

## 3. Smoke-Test the Stdio Protocol

Verify clean JSON-RPC framing (zero stray stdout noise) from any terminal:

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' \
  | uv run --frozen bob-mailer mcp
```

---

## 4. Available MCP Tools

| Tool | Description |
|---|---|
| `bob_health_check` | Returns component health checks (`database`, `api`, `queue`, `templates`, `rate_limiter`) plus SQLite `schema_version` |
| `bob_queue_stats` | Returns pending, processing, submitted, failed, scheduled, and recent throughput metrics |
| `bob_enqueue_email` | Enqueues a sanitized email with optional `idempotency_key`, `client_reference`, `priority`, and `text` |
| `bob_get_job` | Fetches full job record, provider `request_id`, immutable template provenance, and ordered `email_events` timeline |
| `bob_list_dlq` | Lists permanently failed jobs eligible for triage and replay |
| `bob_replay_dlq` | Re-queues a dead-lettered job back into `pending` |
| `bob_list_artifacts` | Lists immutable `TemplateArtifact v1` revisions and canonical SHA-256 digests |
| `bob_webhook_outbox_stats` | Returns pending, retrying, delivered, and `dead_letter` webhook callback counts |
