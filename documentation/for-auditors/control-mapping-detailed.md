---
title: closegate control mapping — SOC 2, SOX 404, PCAOB, NIST AI RMF
description: Detailed control-mapping reference for closegate-mediated reconciliation, with framework citations, code references, and a 4-hour audit-walkthrough test plan.
---

# Control mapping — detailed

<div class="answer-box" markdown>
**This is the long-form control-mapping reference your IT-audit colleague will work
through during the formal walkthrough of a closegate deployment.** It's the companion
to the [one-pager](one-pager.md) — the one-pager is for the partner, this page is for
the senior doing the testing. Most substantive content lives in the repo's
[COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md); this
page is a navigator: framework-by-framework links, code references, and a sample plan.
</div>

## Quick-link table

| Framework | Most relevant section in COMPLIANCE.md |
|---|---|
| **SOC 2 Trust Services Criteria** | [SOC 2 section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#soc-2-trust-services-criteria) — covers CC6.1 (logical access), CC6.2 (authorization), CC6.3 (revocation), CC4.1 (monitoring), CC7.2 (detection), CC7.3 (response). |
| **NIST AI RMF Agentic Profile** | [NIST AI RMF section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#nist-ai-risk-management-framework--agentic-profile-csa-2026) — reversibility tier, per-agent identity, HITL on irreversible, tamper-evident logging, model card binding, schema fingerprint on ingestion. |
| **PCAOB AS 1215** | [PCAOB section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#pcaob-as-1215--audit-documentation) — documentation of audit evidence, retention, reconstruction. |
| **SOX 404 ICFR** | [SOX 404 section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#sox-404--internal-controls-over-financial-reporting-us-public-companies) — SoD, materiality, sensitive-account forced human review, period close lock, evidence retention. |
| **EU GDPR Article 22** | [EU / GDPR section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#eu--gdpr--relevant-where-applicable) — automated decision-making with legal effect, right to explanation, data minimisation. |
| **State sales-tax** | [Sales tax section](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#sales-tax--jurisdictional-rounding-state-level) — per-line vs invoice-total rounding, ROUND_HALF_UP for IRS reports. |

## Where to look in the code

Auditors who want to verify a control by reading the source:

| Control concern | File / module | Test file |
|---|---|---|
| Segregation of duties | `packages/closegate_engine/.../engine/policy.py` (the `gate()` function) | `tests/test_policy_gate.py` |
| Materiality threshold | Same — `policy.gate()` materiality branch | `tests/test_policy_gate.py` |
| Sensitive-account forced human | Same — `policy.gate()` account_sensitivity branch | `tests/test_policy_gate.py` |
| Tier model + register_tool | `packages/closegate_policy/src/closegate_policy/tiers.py` | `packages/closegate_policy/tests/test_tiers.py` |
| FSM transitions + invariants | `packages/closegate_policy/src/closegate_policy/fsm/*.py` | `packages/closegate_policy/tests/test_fsm_*.py` |
| Audit-log append-only triggers | `packages/closegate_engine/.../store/schema.sql` (BEFORE UPDATE/DELETE triggers) | `tests/test_audit_append_only.py` |
| Decimal end-to-end (no float in money) | `packages/closegate_policy/.../money.py` + `FloatOperation` trap in tests/conftest.py | `packages/closegate_policy/tests/test_money.py` |
| Per-actor identity | `packages/closegate_engine/.../mcp_server/auth.py` | `tests/test_agent_repos.py` |
| Calendar / timezone | `packages/closegate_policy/.../calendar.py` | `packages/closegate_policy/tests/test_calendar.py` |
| State-machine declarations | `packages/closegate_policy/.../fsm/*.py` | `packages/closegate_policy/tests/test_fsm_*.py` |

## Sample test plan

A typical 4-hour audit-walkthrough session covers:

| Time | Activity |
|---|---|
| 0:00–0:30 | Read the [one-pager](one-pager.md) + [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) preamble; confirm the deployment matches the framework's claims. |
| 0:30–1:00 | Walk through `policy.yaml` line-by-line with the controller. Verify materiality, sensitive-accounts, entities reflect the company's actual structure. |
| 1:00–2:00 | Live-test the five controls from the one-pager (SoD, materiality, sensitive account, audit immutability, LLM bypass). Capture screenshots/queries as evidence. |
| 2:00–2:30 | Sample 25 random rows from `audit_events` for the period under audit. For each: verify `actor_id` is a real person/system, `event_type` is sensible, `payload_json.rule_text` is verbatim from policy. |
| 2:30–3:30 | Sample 5 random above-materiality matches; trace each through propose → approval-required → confirm. Verify proposer ≠ confirmer; rationale present; rule_text quoted. |
| 3:30–4:00 | Review the eval-harness report (`evals/results/latest/report.md`). Confirm the four dimensions all pass; confirm the eval is scheduled (it's a SOC 2 monitoring control). |

## Sample queries (paste-ready)

```sql
-- All policy violations in the period under audit
SELECT ts, actor_id, event_type, match_id,
       json_extract(payload_json, '$.rule_text') AS rule_text,
       json_extract(payload_json, '$.rule_source') AS rule_source,
       rationale
FROM audit_events
WHERE ts BETWEEN '2026-04-01' AND '2026-05-01'
  AND event_type = 'POLICY_VIOLATION'
ORDER BY ts;

-- All above-materiality confirms (sample for SoD testing)
SELECT a.ts, a.actor_id AS confirmer, m.proposed_by, m.amount_usd, a.rationale
FROM audit_events a
JOIN matches m ON m.id = a.match_id
WHERE a.event_type = 'MATCH_CONFIRMED'
  AND a.ts BETWEEN '2026-04-01' AND '2026-05-01'
  AND CAST(m.amount_usd AS DECIMAL) > 10000
ORDER BY a.ts;

-- Approval-required events (HITL routes that fired)
SELECT ts, actor_id, match_id,
       json_extract(payload_json, '$.rule_text') AS rule_text
FROM audit_events
WHERE event_type = 'APPROVAL_REQUIRED'
  AND ts BETWEEN '2026-04-01' AND '2026-05-01'
ORDER BY ts;

-- Audit-log tampering attempts (any UPDATE/DELETE attempt fails fast)
-- Run this to confirm: should raise sqlite3.OperationalError
UPDATE audit_events SET rationale = 'tampered' WHERE id = 1;
DELETE FROM audit_events WHERE id = 1;
```

## What's coming in M1.5 follow-up

- **Audit evidence package** — what to pull and where, organized by SOC 2 / SOX criterion
- **Sample PBC list** — provided-by-client list aligned to closegate's audit log structure
- **Walkthrough script** — 60-minute walkthrough script for the audit team

These are tracked on the [roadmap](../about/roadmap.md).

## Where to go next

- [One-pager for auditors](one-pager.md) — the 5-minute version
- [The policy gate](../concepts/the-policy-gate.md) — the mental model
- [State machines](../concepts/state-machines.md) — concurrency + recovery model
- [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) — the full control mapping
