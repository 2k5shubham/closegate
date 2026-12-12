# SIEM export of the closegate audit log

`export_audit_jsonl.py` reads `audit_events` (read-only SQLite connection)
and writes one JSON object per line. It uses only the standard library.

The field names follow the Elastic Common Schema: `@timestamp`, `event.*`,
`user.id`, `rule.*`, `observer.*` and `ecs.version`. closegate-specific
fields go under `closegate.*` (match/entry ids, state transition, actor kind,
policy clause, raw payload). The output hasn't been checked with an ECS or
OCSF validator, and it is not an OCSF class mapping.

| closegate event | `event.type` | `event.outcome` |
|---|---|---|
| `POLICY_VIOLATION` | `denied` | `failure` |
| `APPROVAL_REQUIRED` (held for a human) | `denied` | `unknown` |
| `OUTBOX_DEAD_LETTER` | `error` | `failure` |
| `MATCH_*`, `ENTRY_FLAGGED`, `ESCALATION_RESOLVED` | `change` | `success` |
| anything else | `info` | `unknown` |

```bash
# everything
uv run python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db > audit.jsonl

# incremental: only rows after the last shipped id (printed to stderr as last_exported_id=N)
uv run python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db \
    --after-id 1200 --out /var/log/closegate/audit.jsonl
```

Ship the file with whatever already tails JSON logs. Some options: a
Filebeat or Elastic Agent `filestream` input with the `ndjson` parser,
Splunk's Universal Forwarder with `sourcetype=_json`, or a Datadog Agent log
`type: file` source with `source: closegate`. Then key dashboards and alerts
on `event.action`, `event.outcome` and `user.id`. Alerting on
`event.outcome:failure AND user.id:llm:*` is a reasonable starting point.

Tests: `tests/integrations/test_siem_audit_export.py` runs in the default
`uv run pytest`. `smoke_test.py` exports from a DB produced by the real MCP
server.
