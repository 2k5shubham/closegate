---
title: Audit trail — the append-only ledger of gate decisions
description: How closegate records every Allow, Deny, and RequireHumanApproval as an immutable row in audit_events — the contract, schema, and what your auditor will sample.
---

# Audit trail

<div class="answer-box" markdown>
**Every confirm or reject decision the gate makes** — Allow, Deny or RequireHumanApproval — writes one row to closegate's `audit_events` table. This page is the contract: what gets recorded, what's immutable, how to read it, and what your auditor will sample. SQLite triggers reject `UPDATE` and `DELETE` on the table, so neither closegate nor an ordinary SQL client can change a row once written.
</div>

## The contract

`audit_events` is **append-only**. SQLite triggers refuse any UPDATE or
DELETE:

```sql
CREATE TRIGGER audit_no_update
BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TRIGGER audit_no_delete
BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
```

An `UPDATE` or `DELETE` from any SQLite client fails. Someone with
write access to the database file can still drop the triggers, or edit
the file offline, so the triggers are a guard against mistakes and
ordinary access, not proof against a determined insider. Hash-chained
evidence is not implemented; what it would take is discussed in
[#16](https://github.com/esploro-group/closegate/issues/16).

## Schema

```sql
CREATE TABLE audit_events (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  ts            TEXT NOT NULL DEFAULT (datetime('now')),  -- UTC ISO 8601
  actor_id      TEXT NOT NULL REFERENCES actors(id),
  session_id    TEXT,                                      -- not filled by the engine yet
  event_type    TEXT NOT NULL,
  match_id      TEXT REFERENCES matches(id),
  entry_id      TEXT REFERENCES entries(entry_id),
  before_state  TEXT,
  after_state   TEXT,
  rationale     TEXT,
  payload_json  TEXT                                       -- JSON string
);
```

The `payload_json` field is where verbatim rule text lives, alongside
any event-specific extras. It does not record the model version or a
prompt hash today; see [#21](https://github.com/esploro-group/closegate/issues/21).

## Event types

| `event_type` | When emitted | Key payload fields |
|---|---|---|
| `MATCH_PROPOSED` | A matcher or the LLM proposes a match | `match_type`, `amount_usd`, `sl_entry_ids`, `source` |
| `MATCH_CONFIRMED` | Gate allowed a confirm | `auto` (bool), `override` (bool if above materiality) |
| `MATCH_REJECTED` | Gate allowed a reject | `override` (bool if rejecting an engine match) |
| `APPROVAL_REQUIRED` | Gate returned RequireHumanApproval | full clause payload (rule_text + rule_source) |
| `POLICY_VIOLATION` | Gate returned Deny | full clause payload (rule_text + rule_source) |
| `ENTRY_FLAGGED` | An entry transitioned to EXCEPTION | `manual_escalation` (bool) |
| (Future) `INGESTION_*` | Ingestion job lifecycle transitions | adapter, source_fingerprint, row counts |
| (Future) `OUTBOX_*` | Outbox-worker lifecycle | external system, retry count |

The `(Future)` rows land in M0.4 polish + M3.

## What "verbatim rule text" means

When the gate denies or routes to HITL, the response includes a
`PolicyClause`:

```json
{
  "reason": "ACCOUNT_FORCED_HUMAN",
  "rule_text": "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements.",
  "rule_source": "matching_spec.json#/constraint_hard_rules/2"
}
```

The `rule_text` is a **byte-for-byte copy** of the rule in your
`policy.yaml`. Not a paraphrase. Not an enum value. The exact sentence
your audit committee approved.

The `rule_source` is a JSON-pointer style reference — an auditor can
fetch `policy.yaml` from any point in time (it's PR-tracked in git) and
verify the rule text at the source. Combined with the `audit_events.ts`
column, this gives you "what rule was in effect at this exact moment".

## Reading the audit trail

### Recent events

```sql
SELECT ts, actor_id, event_type, match_id, rationale
FROM audit_events
ORDER BY id DESC
LIMIT 50;
```

Or via the MCP resource: `recon://audit` (paginated 50/page).

### All blocked events for a period

```sql
SELECT
  ts, actor_id, event_type, match_id,
  json_extract(payload_json, '$.rule_text') AS rule_text,
  json_extract(payload_json, '$.rule_source') AS rule_source
FROM audit_events
WHERE event_type IN ('POLICY_VIOLATION', 'APPROVAL_REQUIRED')
  AND ts BETWEEN '2026-04-01' AND '2026-05-01'
ORDER BY ts;
```

### Audit for one specific match

```sql
SELECT ts, actor_id, event_type, before_state, after_state, rationale,
       json_extract(payload_json, '$.rule_text') AS rule_text
FROM audit_events
WHERE match_id = 'MATCH-2026-04-0042'
ORDER BY id;
```

Or via MCP: `recon://audit/match/{match_id}`.

### Filter by actor (forensic)

```sql
SELECT ts, event_type, match_id, rationale
FROM audit_events
WHERE actor_id = 'human:alice'
  AND ts > '2026-04-15'
ORDER BY ts;
```

The `query_audit` MCP tool wraps this with safer parameter handling.

## What goes in `payload_json`

The shape varies by event type:

- `POLICY_VIOLATION` and `APPROVAL_REQUIRED`: the clause, that is
  `reason`, the verbatim `rule_text` and its `rule_source`.
- `MATCH_CONFIRMED`: `auto` (true when the engine auto-confirmed during a
  recon pass) or `override` (true when a confirm crossed the materiality
  threshold).
- Other event types: small event-specific fields (see the table above).

The actor's rationale is in the `rationale` column, not in
`payload_json`. The model version and prompt hash are not recorded yet
([#21](https://github.com/esploro-group/closegate/issues/21)); for sessions run through
`closegate-agent`, see [Reasoning replay](reasoning-replay.md) for where
the model and conversation are kept.

Example `POLICY_VIOLATION` payload:

```json
{
  "reason": "SOD_SAME_ACTOR",
  "rule_text": "The same agent/process that proposes a match cannot also confirm it (segregation of duties).",
  "rule_source": "matching_spec.json#/constraint_hard_rules/1"
}
```

## How to verify tamper-evidence

Run the CLI check:

```sh
closegate-engine audit verify
```

This writes a probe row, then checks that an `UPDATE` and a `DELETE`
on it are both refused, and exits non-zero if either succeeds. It checks
that the triggers are in place; it does not inspect existing rows or
detect past tampering. (The probe row stays in the log; see
[#9](https://github.com/esploro-group/closegate/issues/9).) Schedule it as a
SOC 2 monitoring control:

```yaml
# .github/workflows/audit-monitor.yml (example)
on:
  schedule:
    - cron: '0 6 * * *'  # nightly at 06:00 UTC
jobs:
  verify:
    steps:
      - run: closegate-engine audit verify
      - on-failure: alert security team
```

The triggers do not protect against someone who copies the SQLite
file, modifies it offline and puts it back. Hash-chaining is not
implemented. Until it is, the operational control is:

1. Restrict filesystem access to `data/recon.db`
2. Daily backup to immutable storage (S3 Object Lock / Azure Blob
   immutability)
3. Compare SHA-256 of the live DB against the last backup nightly

## Retention

closegate imposes no retention. The financial-services norm is **7 years**
per SEC 17 CFR 240.17a-4. Configure your backup pipeline accordingly.

For PCAOB-inspected entities, retention is until "the audit work papers
related to the engagement could reasonably be expected to be retained,
plus 7 years". In practice, treat it as forever.

## Where to go next

- [The policy gate](the-policy-gate.md) — the source of every audit row
- [Segregation of duties](segregation-of-duties.md) — most cited control in audit samples
- [Materiality](materiality.md) — second-most cited
- [For auditors: one-pager](../for-auditors/one-pager.md) — the auditor-facing version with sample queries
- [Control mapping (detailed)](../for-auditors/control-mapping-detailed.md) — sample test plan + paste-ready queries
