---
title: closegate audit evidence package — SOC 2, SOX 404, PCAOB sampling
description: What to pull from a closegate deployment for SOC 2, SOX 404, or PCAOB-style sampling — paste-ready SQL queries, PBC checklist, and walkthrough script.
---

# Audit evidence package

<div class="answer-box" markdown>
**This page tells you what to pull from a closegate deployment for SOC 2, SOX 404, or
PCAOB-style sampling.** Hand it to your IT-audit colleague along with the
[one-pager](one-pager.md) and the [control-mapping detail](control-mapping-detailed.md).
closegate produces evidence in three forms — the audit log, eval reports, and the
policy file — and this page provides paste-ready SQL queries, a sampling pattern, and
a provided-by-client checklist aligned to Type 2 audit expectations.
</div>

## Evidence catalog (what's available)

closegate produces evidence in three forms:

| Form | Where | What's in it |
|---|---|---|
| **Audit log** | `recon.db` → `audit_events` table | Every gate decision, every state transition, every blocked event with verbatim policy rule text |
| **Eval reports** | `evals/results/<timestamp>/report.md` + `report.json` | Continuous evaluation across 4 dimensions; one report per run |
| **Policy file** | `policy.yaml` (git-tracked) | The contract the gate enforces; PR-reviewed |

Plus secondary evidence in:

- `recon.db` → `matches`, `entries` tables (transactional state)
- `recon.db` → `outbox` table (external-effect dispatch records)
- `agent.db` → session traces (LLM conversation history; M2 expansion)
- Engine logs (stdout/stderr; configurable via standard Python logging)

## Sampling pattern (recommended for Type 2 audits)

For a 12-month audit period, the recommended sample is:

| Population | Sample size | Selection method |
|---|---|---|
| All `MATCH_CONFIRMED` events above materiality | 25 random | `ORDER BY RANDOM() LIMIT 25` |
| All `POLICY_VIOLATION` events | 25 random (or all if < 25) | `ORDER BY RANDOM() LIMIT 25` |
| All `APPROVAL_REQUIRED` → `APPROVAL_GRANTED` round-trips | 25 random | join on `match_id` |
| All `EXCEPTION_ESCALATED` events | All | `WHERE event_type = 'EXCEPTION_ESCALATED'` |
| All `policy.yaml` changes (git log) | All | `git log policy.yaml` |
| Eval-harness runs | 1 per week (52 expected) | latest in each ISO-week |
| Outbox dead-letter events | All | `WHERE status = 'DEAD_LETTER'` |

Adjust sample sizes per your firm's standards; closegate's data model
supports any sampling strategy you'd run against a traditional ERP.

## Paste-ready queries

### Above-materiality confirms (SoD + materiality test)

```sql
SELECT
  a.ts, a.actor_id AS confirmer, m.proposed_by, m.match_type,
  m.amount_usd, m.currency, a.rationale,
  json_extract(a.payload_json, '$.model') AS model,
  json_extract(a.payload_json, '$.prompt_template_hash') AS prompt_hash
FROM audit_events a
JOIN matches m ON m.id = a.match_id
WHERE a.event_type = 'MATCH_CONFIRMED'
  AND a.ts BETWEEN ? AND ?
  AND CAST(m.amount_usd AS DECIMAL) > 10000  -- your materiality threshold
ORDER BY RANDOM()
LIMIT 25;
```

For each sampled row, verify:

1. `confirmer` and `proposed_by` are different actors (SoD)
2. `confirmer` is `human:*` (above-materiality requires human)
3. `rationale` is non-empty and meaningful
4. `model` and `prompt_hash` are populated

### Policy violations + their rule text

```sql
SELECT
  ts, actor_id, event_type, match_id,
  json_extract(payload_json, '$.reason') AS reason,
  json_extract(payload_json, '$.rule_text') AS rule_text,
  json_extract(payload_json, '$.rule_source') AS rule_source,
  rationale
FROM audit_events
WHERE event_type IN ('POLICY_VIOLATION', 'APPROVAL_REQUIRED')
  AND ts BETWEEN ? AND ?
ORDER BY ts;
```

For each row, verify:

1. `rule_text` is verbatim from `policy.yaml` (cross-reference via
   `rule_source` JSON pointer + the git history of `policy.yaml`)
2. `actor_id` is identifiable
3. The `reason` enum value is one of the known `PolicyReason` values
   (no rogue codes)

### Aged-exception escalations

```sql
SELECT
  ts, entry_id, rationale,
  json_extract(payload_json, '$.account_code') AS account,
  json_extract(payload_json, '$.amount') AS amount,
  json_extract(payload_json, '$.age_business_days') AS age_days,
  json_extract(payload_json, '$.threshold_business_days') AS threshold
FROM audit_events
WHERE event_type = 'EXCEPTION_ESCALATED'
  AND ts BETWEEN ? AND ?
ORDER BY ts;
```

For each row, verify:

1. `age_days >= threshold` (the sweeper's logic was correct)
2. The escalation produced a controller follow-up (cross-reference
   to subsequent audit rows for the same `entry_id`)
3. The sweeper actor is `engine:sweeper` (system, not human)

### Tamper-evidence test

Run interactively:

```sql
-- Should raise: SQLITE_CONSTRAINT
UPDATE audit_events SET rationale = 'tampered' WHERE id = 1;

-- Should raise: SQLITE_CONSTRAINT
DELETE FROM audit_events WHERE id = 1;

-- Verify the audit log is unchanged
SELECT COUNT(*) FROM audit_events;
```

Or via the CLI:

```sh
closegate-engine audit verify
```

This walks the table and asserts the BEFORE UPDATE / BEFORE DELETE
triggers are in place. Treat any failure as a SEV-1.

### Policy change history

```sh
git log --follow --pretty=format:'%h %an %ai %s' -- policy.yaml
git diff <commit-1> <commit-2> -- policy.yaml
```

For each change, verify:

1. The commit was reviewed (PR + reviewer approval per your process)
2. Material changes (materiality threshold, new constraint_hard_rule)
   were audit-committee approved
3. The eval harness was re-run after the change (CI artifact)

### Eval-harness regression check

```sh
ls -la evals/results/   # see all runs
cat evals/results/latest/report.md
```

For each weekly sample, verify:

1. All 4 dimensions show "OK" status
2. Pass rates are within your tolerance band of historical baseline
3. The eval ran against the policy version in effect that week
   (cross-reference `policy.yaml` git history)

## Provided-by-Client (PBC) checklist

The standard PBC list closegate satisfies:

| Item | Where to get it |
|---|---|
| Policy file in effect during the audit period | `git show <commit>:policy.yaml` for each effective commit |
| List of all actors (humans, engines, LLMs) | `SELECT * FROM actors ORDER BY created_at` |
| Sample of matches confirmed during the period | Above-materiality query above |
| All policy-violation events | Policy-violation query above |
| Tamper-evidence test results | `closegate-engine audit verify` output |
| Eval-harness reports | `evals/results/<ts>/report.{md,json}` for each run |
| Schema documentation | `packages/closegate_engine/.../store/schema.sql` |
| Architecture diagram | [README.md](https://github.com/esploro-group/closegate/blob/main/README.md) |
| Control-mapping documentation | [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) |
| Threat model + incident response | [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) |

## Walkthrough script (60 minutes with the client)

A typical audit walkthrough:

| Time | Activity | Artifact |
|---|---|---|
| 0:00–0:10 | Read the [one-pager](one-pager.md); confirm the deployment matches the framework's claims | One-pager + COMPLIANCE.md |
| 0:10–0:20 | Walk through `policy.yaml` line-by-line with the controller; verify materiality, account sensitivity, entities reflect the company's actual structure | Live policy.yaml |
| 0:20–0:40 | Live-test the five controls (SoD, materiality, sensitive account, audit immutability, LLM bypass); capture screenshots | Demo UI + MCP Inspector |
| 0:40–0:50 | Sample 25 random `audit_events` rows for the period; for each, verify actor / event_type / payload / rule text are sensible | SQL query above |
| 0:50–1:00 | Review the latest eval-harness report; confirm 4 dimensions pass; confirm scheduled to run | `evals/results/latest/report.md` |

For SOC 2 Type 2: repeat the sampling for each quarter.

## What this evidence does NOT cover

Be honest about the boundary:

- **Operational practices.** The audit log says "alice approved at
  09:42"; it doesn't tell you whether alice was on her phone in a
  Starbucks vs at her desk reviewing the diff. Operational controls
  (where work happens, when, by whom) are the deployment's policy,
  not closegate's.
- **Source-system data quality.** closegate processes what the
  ingestion adapters give it. If your NetSuite export is wrong,
  closegate is reconciling wrong data and the audit log will show
  that — but won't say "the upstream is wrong".
- **LLM-provider security.** closegate composes with the Claude
  Agent SDK. Anthropic's controls are out of scope for the closegate
  evidence package; they have their own SOC 2 + audit posture.

## Where to go next

- [One-pager](one-pager.md) — the 5-minute summary
- [Control mapping (detailed)](control-mapping-detailed.md) — by-
  framework breakdown with code references
- [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) — the full control mapping
- [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) — threat model + go-live checklist
- [Audit trail (concept)](../concepts/audit-trail.md) — the schema walkthrough
