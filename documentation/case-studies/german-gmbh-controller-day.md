---
title: A day in the life — German GmbH controller
description: Composite day-in-the-life narrative of a German GmbH controller using closegate during close week — HGB / IFRS-for-SMEs, EUR base, TARGET2 calendar.
---

# A day in the life — German GmbH controller

<div class="answer-box" markdown>
**Composite narrative.** Anke is the financial controller at a
Munich-based B2B SaaS GmbH (~80 people, €9M ARR, HGB +
IFRS-for-SMEs convergence). It's the second business day of close
week. This walk-through follows her through closegate from morning
Slack triage through anomaly review, HITL approvals, and the
end-of-day handoff to her CFO in Tokyo.
</div>

## 07:55 — Frühstück & Slack

Anke checks the closegate Slack channel from her Küche before
heading to the office. One message overnight: a duplicate-
reference anomaly flagged on the Datadog invoice. She mentally
flags it for the morning.

## 08:30 — desk

The closegate workspace loads. The KPI strip shows the close
moving steadily. **Anomaly signals** panel surfaces two items:

- **HIGH** · Duplicate reference · 2 entries on account 6800
  (`INV-2026-04-088` posted twice within the last 30 days)
- **MEDIUM** · Round fat-finger · 1 entry · €9,950 on account 6010
  (just under the €10,000 materiality threshold)

She opens the duplicate reference. The first instance posted
14 April; the second 28 April. Same vendor (Datadog), same
amount, same reference. She pulls up the Datadog billing portal
in another tab. **There are two invoices**: one for the Pro tier,
one for an Observability add-on the team turned on mid-month.
Same reference number was reused by Datadog's invoicing system —
not a fraud signal, just a vendor billing quirk.

She *dismisses* the anomaly for the session with a typed note
*"Datadog reuses ref no. across line items; verified on portal."*
The note doesn't persist to audit because dismissals are session-
local (and intentionally so — see the
[anomaly signals concept doc](../concepts/anomaly-signals.md)).

## 09:30 — VAT reconciliation

Today's heavy work: the April Umsatzsteuer-Voranmeldung (monthly
VAT return). Anke pulls last month's VAT control account audit
log:

```sh
sqlite3 data/recon.db \
  "SELECT actor_id, event_type, ts, rationale FROM audit_events
   WHERE entry_id IN (SELECT entry_id FROM entries WHERE account_code IN ('1776','1771'))
   AND ts BETWEEN '2026-04-01' AND '2026-05-01'
   ORDER BY ts;"
```

Every output-VAT posting carries `actor_id` + rationale. She
exports the result to a CSV for the DATEV upload to ELSTER (the
German tax authority's electronic filing system).

The audit-committee policy is *force-HITL on every output-VAT
posting* — this is in `policy.yaml` as `account_sensitivity:
{"1776": {tier_override: T2, ...}}`. Every line in the export has
a human actor; she's the audit trail.

## 10:30 — Steuerberater call

Bi-weekly call with the Steuerberater (tax advisor). He asks
about three specific transactions that crossed €5,000 in March:

1. Office furniture procurement (capex vs. opex question)
2. Marketing event in Berlin (geistige-Leistung classification)
3. SaaS reseller contract with a Bulgarian counterparty (reverse-
   charge applicability)

For each she pulls up the workspace, finds the match, opens the
glass-box drilldown. The reasoning the AI agent (Claude via MCP)
used during the original classification is on the audit row.
For #3 the agent had explicitly flagged the reverse-charge
question to her ahead of approval; her rationale on the
`MATCH_CONFIRMED` audit row says *"reverse-charge applies per
§13b UStG; treated B2B intra-EU service per BMF guidance
14.2024."*

The Steuerberater: *"Sehr gut, das war meine Frage."* Moves on.

## 12:00 — Mittagspause

She's offline 60 minutes. Closegate keeps draining the outbox in
the background; the aged-exception sweeper doesn't fire for
anything that hasn't crossed the 5-TARGET2-business-day threshold.

## 13:00 — intercompany reconciliation

The GmbH has one intercompany position with the US parent (a small
mgmt-fee allocation arrangement). She filters the workspace to
`account_code = 1500` (Intercompany Receivable).

Two matches in PROPOSED state, both routed to HITL because of the
sensitive-account tag. She approves both with rationale *"Q1
mgmt-fee allocation per ICA dated 2026-01-15."*

The US parent's controller (different actor, different timezone)
will see the corresponding `2500 Intercompany Payable` matches in
her queue when she logs in at 09:00 ET (~5 hours from now). Both
sides record the same audit trail; the consolidation runs
downstream in the parent's NetSuite consolidator.

## 14:00 — multi-tz overlap awareness

The amber multi-tz overlap banner is at the top of the workspace.
She knows from the [overlap concept doc](../concepts/multi-tz-close-overlap.md)
that her cutoff (Berlin 23:59 = 21:59 UTC) happens an hour before
UK and ~6 hours before US.

So when a US vendor posts a December 31 invoice that reaches the
ledger at midnight Berlin time on January 1 — for GmbH that's
already January; for US parent that's still December. The team's
documented rule: **fold the GmbH transaction into the period the
US parent reports it in**, with a German bookkeeping note
explaining the timing.

This works because the auditor has been briefed on the rule via
the [walkthrough script](../for-auditors/walkthrough-script.md);
the audit log carries the rule's documentation reference on every
fold-decision rationale.

## 15:00 — engineering check-in

The CTO drops by her desk. Their AI engineer wants to wire Claude
into the procurement-approval flow. Anke says yes on one
condition: *every approval Claude proposes must go through
closegate's policy gate*. The CTO nods — that's what they assumed.

The engineer's MCP wiring is straightforward: register the agent
with actor id `llm:claude-procurement-v1`, connect to the running
closegate-engine MCP server. All approvals come back through the
gate; SoD enforced automatically.

## 16:30 — eval review

Anke checks the nightly eval results in the Advanced tab. Steady
across all four dimensions. She's been watching the *override-
policy enforcement* number specifically since the recent change
to add Lieferantenbankwechsel-related sensitivity to the policy.
21/21 still passes.

## 17:30 — Feierabend

She closes the laptop. Tomorrow is the third business day of
close week; she'll handle the cash-pooling reconciliation
(German-specific given how Hausbank arrangements work). Today's
ledger is steady.

## What's specific to the German context

- **HGB + IFRS dual mindset** — German GAAP (HGB) coexists with
  IFRS for the SME-converged subset. closegate doesn't enforce a
  framework; the policy doc cites which.
- **Steuerberater integration** — the bi-weekly call is the
  norm; the audit log makes it productive instead of
  reconciliation-heavy.
- **VAT (Umsatzsteuer) prominence** — sensitive-account tier on
  every VAT line is the default; the
  [EU SaaS starter policy](../policy-library/starter-policies/eu-saas.md)
  ships it.
- **TARGET2 calendar** — both Good Friday and Easter Monday close
  the entity for cash purposes; the aged-exception sweeper
  respects this automatically.
- **Bundesbank reporting** — for cross-border transactions above
  €12,500, separate AWV reporting. closegate doesn't generate
  AWV files; the audit log makes the underlying data
  reproducible.

## See also

- [UK SaaS controller day](uk-controller-day.md)
- [Indian SaaS finance lead day](indian-saas-finance-lead-day.md)
- [EU B2B SaaS starter policy](../policy-library/starter-policies/eu-saas.md)
- [Multi-timezone close overlap](../concepts/multi-tz-close-overlap.md)
