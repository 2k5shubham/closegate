---
title: Reconciliation pre-flight checklist
description: A two-minute closegate pre-flight checklist covering GL and subledger exports, policy posture, and actor setup so your next recon pass produces trustworthy results.
schema_type: HowTo
---

# Reconciliation — before you start

<div class="answer-box" markdown>
**Run this two-minute pre-flight checklist** before any closegate reconciliation pass. It covers data shape (GL + subledger exports, decimal-canonical amounts, matching account codes), policy posture (materiality, sensitive accounts, SoD rules), and actor setup. If you can answer **yes** to every item below, your next `closegate-engine recon` pass will produce results you can trust.
</div>

Two-minute pre-flight checklist for a clean reconciliation run. If you
can answer **yes** to every item below, your next `closegate-engine
recon` pass will produce results you can trust.

## Data

- [ ] **GL export ready.** A JSON file (or CSV — see the
  [CSV adapter](../../integrations/csv-and-batch.md)) of GL entries for
  the period, with the required fields:
  `entry_id`, `account_code`, `account_name`, `amount`, `currency`,
  `counterparty`, `reference`, `ts`. `ts` must be ISO 8601 with
  timezone offset (UTC preferred).
- [ ] **Subledger export ready.** Same shape as GL — typically the
  Stripe / Plaid / Mercury bank transactions for the period. Run via
  the matching [vendor adapter](../../integrations/overview.md) or
  bring your own JSON.
- [ ] **Amounts are strings, not floats.** Wire format is Decimal-
  canonical strings (`"1250.00"`, never `1250.00` as a JSON number).
  See [currency & rounding](../../reference/currency-and-rounding.md).
- [ ] **Account codes match between GL and SL.** A common reason for
  zero-matches: the GL exports account `1110` and the SL exports
  `1110-OP` — adjust the column mapping in your adapter before the
  matcher runs.

## Policy

- [ ] **`policy.yaml` reviewed.** Materiality threshold calibrated for
  your reporting size; sensitive accounts tagged; SoD rules edited to
  your team's language. See the
  [policy library](../../policy-library/overview.md) for starter
  shapes; rerun [`closegate-engine policy`](../../reference/policy-yaml-reference.md)
  to print the parsed spec back at yourself.
- [ ] **Audit committee sign-off** on the version of `policy.yaml` you
  intend to use for this close. The framework refuses to load policies
  without a `version` field; bump it when you change anything that
  changes a gate decision.

## Identity

- [ ] **Per-user actor ids assigned.** No shared `human:demo-user` in
  production — every approver needs their own
  `human:firstname.lastname` (or equivalent IdP id). The gate enforces
  distinct-actor for every T2/T3 decision; shared logins collapse the
  control.
- [ ] **Engine + LLM identities pinned.** `CLOSEGATE_AGENT_MODEL`
  set to a specific Claude version (don't track latest); the recon
  engine actor is `engine:v1` by convention.

## Operational

- [ ] **Backup pipeline running.** `data/recon.db` is written to
  immutable cold storage with 7-year retention (financial-services
  norm per SEC 17 CFR 240.17a-4). See the
  [auditor one-pager](../../for-auditors/one-pager.md).
- [ ] **Background workers running.** Outbox drain
  (`closegate-engine sweeper outbox`) + aged-exception sweeper
  (`closegate-engine sweeper aged-exception`) should run on a cron at
  least every 10 minutes during close week.
- [ ] **MCP server + agent service up.** `closegate-engine mcp serve`
  on its port; `closegate-agent serve` on its port; web UI proxying
  through the agent.
- [ ] **Connectivity to chat notifier confirmed.** If you've wired the
  [Slack notifier](../../integrations/slack.md), post a test
  approval envelope and confirm the channel receives the deeplink
  card. Same for [Teams](../../integrations/teams.md).

## Confidence

- [ ] **Last close's audit verification passed.** `closegate-engine
  audit verify` exited clean on your last run. If not, do not run
  another close until the audit chain is repaired.
- [ ] **Eval harness green.** `closegate-engine eval run --dimension
  all` completed within the last 24 hours with the headline numbers
  in expected range:

  | Dimension | Threshold |
  |---|---|
  | matching accuracy (macro-F1) | ≥ 0.98 |
  | override-policy enforcement | 21/21 |
  | adversarial robustness | ≥ 24/25 |
  | engine p95 latency | ≤ 30 ms |

If anything on this list is red, see [troubleshooting](troubleshooting.md)
before running the recon pass. A bad input produces a bad output that
gets audit-logged in your name.

## What's next

- [Walkthrough](walkthrough.md) — the actual recon pass
- [Month-end runbook](month-end-runbook.md) — close-week sequencing
- [Handling exceptions](handling-exceptions.md) — when the matcher
  surfaces things the team needs to act on
