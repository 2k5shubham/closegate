---
title: closegate sample PBC list — provided-by-client audit checklist
description: Starter provided-by-client (PBC) list for a closegate-mediated close audit. closegate auto-furnishes most items via CLI or SQL; the team supplies the rest.
---

# Sample provided-by-client (PBC) list

<div class="answer-box" markdown>
**This is a starter provided-by-client (PBC) list for an audit that touches a
closegate-mediated close.** closegate auto-furnishes most items from the audit log via
a single CLI command or SQL query; the team supplies the rest (network diagram, IdP
provisioning report, audit-committee minutes). The "Source" column tells you which side
produces each artefact. Auditors: hand to the engagement team as a starting point.
Adopters: pre-pull closegate items to a read-only shared folder before audit week.
</div>

Auditors: hand this list to the engagement team as a starting point.
Adopt or trim per your audit scope.

Adopters: pre-pulling the closegate-auto-furnished items into a
read-only shared folder before audit week saves the team from
scrambling. The
[audit evidence package](audit-evidence-package.md) page has the
pulling commands.

## Period scoping

| # | PBC item | Source | Format |
|---|---|---|---|
| 1 | Closed period date range + entity scope | client (Excel) | docx / spreadsheet |
| 2 | `policy.yaml` in effect for the period, with version hash | **closegate** | `closegate-engine policy --as-of <date>` |
| 3 | Audit-committee meeting minutes approving the policy version | client | PDF |
| 4 | List of distinct human approvers active during the period | **closegate** | `audit-events` filtered to event_type `MATCH_CONFIRMED`, distinct actors |

## Reconciliation

| # | PBC item | Source | Format |
|---|---|---|---|
| 5 | Close-summary JSON per account in scope | **closegate** | `closegate-engine close-summary --account <code>` |
| 6 | Full audit log for the period | **closegate** | `closegate-engine audit tail --since <start> --until <end>` |
| 7 | Audit verification check | **closegate** | `closegate-engine audit verify` (must exit 0; capture output) |
| 8 | Sample of 20 confirmed matches with glass-box replay | **closegate** | per-match drilldown export |
| 9 | Sample of all rejected matches with rationale | **closegate** | filtered audit query |
| 10 | All exceptions carried forward + their rationale | **closegate** | `closegate-engine state` + exception sheet |
| 11 | Engine + LLM identities + model versions | **closegate** | session-trace export |

## AP 3-way match (if in scope)

| # | PBC item | Source | Format |
|---|---|---|---|
| 12 | Vendor master diff over the period | **closegate** | `ap_records` filtered to vendor_master kind, with `last_changed_*` fields |
| 13 | All `VENDOR_BANK_CHANGE` matches + their resolution | **closegate** | ThreeWayMatch records with outcome filter |
| 14 | Payment runs submitted during the period | **closegate** | `ap_records` filtered to payment_run kind, status `SUBMITTED`/`SETTLED` |
| 15 | SoD chain (requestor / approver / payer) for each payment run | **closegate** | session-trace export per payment_run_id |
| 16 | Bank statement reconciliation to payment-run submissions | client | spreadsheet or bank-export PDF |

## Controls + technology

| # | PBC item | Source | Format |
|---|---|---|---|
| 17 | Network diagram showing closegate's deployment | client | docx / PNG |
| 18 | Backup pipeline configuration + recent restore drill | client | runbook + drill log |
| 19 | Outbox dead-letter queue contents for the period | **closegate** | `SELECT * FROM outbox WHERE status='DEAD_LETTER' AND created_at_utc BETWEEN ...` |
| 20 | Aged-exception sweeper logs | **closegate** | sweeper invocation log + audit events with event_type `EXCEPTION_AGED` |
| 21 | Eval harness results during the period | **closegate** | `evals/results/2026-04-*/report.md` |
| 22 | Incident playbook executions, if any | client | incident reports |

## Identity + access

| # | PBC item | Source | Format |
|---|---|---|---|
| 23 | List of `actors` records active during the period | **closegate** | `SELECT * FROM actors WHERE last_seen BETWEEN ...` |
| 24 | IdP provisioning report for those actors | client | IdP export |
| 25 | Service-account credentials rotation log | client | secrets-manager export |

## Compliance mappings

| # | PBC item | Source | Format |
|---|---|---|---|
| 26 | SOC 2 control mapping for the period | **closegate** | `COMPLIANCE.md` + per-control evidence in audit log |
| 27 | SOX 404 control narrative (if applicable) | client + closegate | client narrative cites closegate audit log per control |
| 28 | NIST AI RMF Agentic Profile checklist | **closegate** | mapping doc + tier annotations in `mcp/server.json` |

## What "closegate auto-furnishes" actually means

Each item marked **closegate** in the Source column has a single CLI
command or one SQL query that produces it. The
[audit evidence package](audit-evidence-package.md) walks through the
exact commands. The team's audit-prep work is:

1. Run the commands listed in the audit-evidence-package guide.
2. Stash output in a read-only shared folder organised by PBC #.
3. Hand the folder to the audit team.

For comparison: in a manual / Excel close, items 5–11 require ~2 days
of spreadsheet wrangling per period. closegate produces them in
minutes.

## Common adoption gaps

- **Item 3 (audit-committee minutes).** Many adopters skip the
  formal sign-off step and just check the policy into source
  control. Get a real minute on file; the auditor will ask.
- **Item 17 (network diagram).** A 10-minute draw.io that shows
  closegate's deployment is enough — don't overengineer this.
- **Item 22 (incident playbook executions).** Even a "no incidents
  this period" entry on a log is the right artefact. Empty is
  acceptable; missing is not.

## See also

- [Audit evidence package](audit-evidence-package.md) — the deeper
  read with exact commands
- [One-pager](one-pager.md) — the 5-minute auditor overview
- [Control mapping (detailed)](control-mapping-detailed.md) — per-
  control walkthrough
- [Walkthrough script](walkthrough-script.md) — what to show an
  auditor in a 60-min live walkthrough
