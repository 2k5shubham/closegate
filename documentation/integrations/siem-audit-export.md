---
title: Export the closegate audit log to a SIEM (JSON Lines)
description: Export closegate's append-only audit_events as ECS-style JSON Lines with an incremental cursor, for Splunk, Datadog or Elastic.
---

# SIEM audit export

Script: [`examples/siem-audit-export/export_audit_jsonl.py`](https://github.com/esploro-group/closegate/tree/main/examples/siem-audit-export)
(standard library only).

```bash
uv run python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db > audit.jsonl
uv run python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db \
    --after-id 1200 --out /var/log/closegate/audit.jsonl   # incremental; prints last_exported_id=N
```

Each line is one `audit_events` row. ECS field names are used where they
fit (`@timestamp`, `event.action`, `event.outcome`, `event.type`,
`user.id`, `rule.name`/`rule.description`/`rule.reference`,
`ecs.version`). closegate-specific data goes under `closegate.*`. Policy
refusals carry the verbatim rule text in `rule.description`. The format
is ECS-style but hasn't been validated against the ECS or OCSF schemas.

Ship the file with an agent that tails NDJSON: Filebeat or Elastic Agent
`filestream` with the `ndjson` parser, Splunk Universal Forwarder with
`sourcetype=_json`, or a Datadog Agent `type: file` log source.

The exporter opens the database read-only. `event.sequence` is the audit
row id, which only grows because the table is append-only, so it works as
a cursor. Unit tests are in `tests/integrations/test_siem_audit_export.py`.
See also [Audit trail](../concepts/audit-trail.md).
