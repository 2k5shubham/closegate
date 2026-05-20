# Compliance & control mapping

closegate is a Python library; libraries cannot be SOC 2 / ISO 27001 / FedRAMP
*certified*. What this document does is map every closegate feature to the
control families adopters cite during their *own* audits — so the text below
is reusable in your auditor walkthrough package.

This page is **engineered as evidence, not marketing**. Every claim is tied to
a code path or a SQLite trigger that an auditor can grep. If a control here
is not enforced in code, please open an issue.

---

## SOC 2 (Trust Services Criteria — 2017 with 2022 Points of Focus)

| Criterion | What closegate does | Where in code |
|---|---|---|
| **CC6.1** Logical access security — *each user is uniquely identifiable, privileged actions are attributable* | Per-actor identity (`Actor.id`, `Actor.kind` ∈ {human, engine, llm}). Identity is bound to the MCP transport (`X-Actor-Id` header), not accepted as a tool parameter. The LLM's actor ID and a human reviewer's actor ID are always distinct. | `closegate_engine/mcp_server/auth.py`, `closegate_engine/domain/models.py`, ADR 0003 |
| **CC6.2** Authorization — *prior to issuing system credentials, registers each user* | Actors are upserted on first contact with a verified identity claim from the transport layer; no anonymous calls. | `closegate_engine/mcp_server/auth.py:resolve_actor` |
| **CC6.3** Logical access removal — *credential revocation* | Actor records support deactivation; gate refuses transitions for inactive actors. (Active enforcement: see `Actor` model field — schema slot reserved.) | `closegate_engine/store/schema.sql` (actors table), policy gate |
| **CC4.1** Monitoring — *evaluating the design and operating effectiveness of controls* | The eval harness (`make eval`) is itself a continuous monitoring control: matching accuracy, policy enforcement, adversarial robustness, latency. Reports persist as evidence. | `eval/` |
| **CC7.2** Detection — *detect and respond to security events* | Every blocked event records a `POLICY_VIOLATION` audit row with verbatim rule text + JSON-pointer source. Rejected adversarial-prompt attempts append a permanent record. | `closegate_engine/engine/service.py`, `audit_events` table |
| **CC7.3** Response — *evaluate, contain, and remediate* | The exception lifecycle FSM (`closegate_policy.fsm.exception`) takes detected exceptions through assignment → investigation → resolution / dismissal / escalation, with SoD enforcement and auditable dual-human resolution at the manager-escalation step. | `closegate_policy/fsm/exception.py` |

## NIST AI Risk Management Framework — Agentic Profile (CSA, 2026)

| Profile element | What closegate does | Where in code |
|---|---|---|
| **Reversibility tier classification** | Every tool, FSM transition, and gate decision is tagged with a tier: T0 read-only/propose, T1 reversible, T2 reversible+above-materiality requires HITL, T3 irreversible requires dual-HITL. | `closegate_policy/tiers.py`, `closegate_policy/fsm/*.py` |
| **Per-agent identity with accountable human owner** | Actor records distinguish `human`, `engine`, `llm`. LLM actors bind to a session ID; the session in turn binds to a human owner via the transport. | `closegate_engine/domain/models.py:Actor`, `closegate_agent/main.py` (session creation) |
| **HITL on irreversible actions** | T3 transitions (e.g. period-close `reopen`) require `requires_distinct_human=True` — two distinct human actors must both confirm. The agent loop never satisfies T3 alone. | `closegate_policy/fsm/period_close.py`, `closegate_policy/fsm/base.py:transition` |
| **Tamper-evident logging** | `audit_events` table has `BEFORE UPDATE` and `BEFORE DELETE` triggers that raise `ABORT`. Records are insert-only by SQLite contract. (Hash-chaining is on the M5 roadmap.) | `closegate_engine/store/schema.sql` |
| **Model card + evidence binding** | Every gate decision logs the model version and prompt template hash via `payload_json`. (Full hash-chained evidence binding is M5.) | `closegate_engine/store/repos.py:AuditRepo.write` |

## PCAOB AS 1215 — Audit documentation

| Requirement | What closegate does |
|---|---|
| Documentation of audit evidence | `audit_events` is permanent (append-only via triggers); records carry actor, event_type, before/after state, rule_text + rule_source, and a free-form `payload_json`. |
| Retention | The schema imposes no TTL; deployers should configure backup/archival to meet the financial-services 7-year norm. |
| Reconstruction | The `recon://audit` MCP resource and `closegate-engine audit verify` CLI replay any historical period's gate decisions. The combination of stored model version + rule text + prompt template hash + tool input snapshot lets an auditor reconstruct what the AI acted on. |

## SOX 404 — Internal controls over financial reporting (US public companies)

| Control | What closegate does |
|---|---|
| **Segregation of duties** | The defining check in `policy.gate(...)`. SoD applies at three levels: (a) match-confirm requires `proposer.id ≠ confirmer.id`, (b) approval envelopes require `requires_distinct_actor=True`, (c) period reopen requires `requires_distinct_human=True`. Tested in `tests/test_policy_gate.py` and `closegate_policy/tests/test_fsm_*.py`. |
| **Materiality thresholds** | Configured in `policy.yaml` (legacy: `matching_spec.json#/materiality_threshold_usd`). Below: T1 auto-confirm OK. Above: T2 — gate routes to HITL with verbatim rule text. |
| **Sensitive-account forced human review** | `chart_of_accounts.json` per pack tags accounts with `sensitivity: forced_human` (e.g. customer funds, intercompany). The gate refuses non-human actors on these. |
| **Mandatory rationale for material overrides** | Above-materiality confirms require non-empty `rationale`; below-materiality auto-confirm rationale is captured in audit but optional. |
| **Audit trail for IT controls testing** | Every gate decision (Allow / RequireHumanApproval / Deny) appends an audit row. Auditors can sample any period and replay every decision. |

## Sales tax & jurisdictional rounding (state-level)

| Concern | What closegate does |
|---|---|
| Per-line vs invoice-total rounding | The choice is configurable per filer in `policy.yaml`. Each invoice persists which mode was used so a state auditor can verify consistency. (Reference workflow ships in M3.) |
| ROUND_HALF_UP for IRS reports | `closegate_policy.money.Money.quantize(places, mode='half_up')` adapter supplies the IRS Pub 17 convention. Default is `ROUND_HALF_EVEN` (GAAP/IFRS-aligned). |
| Cross-state nexus reasoning | Out of scope for closegate — see Anrok / Avalara / TaxJar for real determinations. closegate consumes their output via the IngestionAdapter contract. |

## EU / GDPR — relevant where applicable

| Concern | What closegate does |
|---|---|
| **Article 22** — automated decision-making with legal effect | Every T2/T3 action requires a human; T0/T1 auto-actions are reversible and auditable. Adopters who process personal data should configure their `policy.yaml` so any account or transaction touching personal data is forced-human (sensitivity=forced_human). |
| Right to explanation | The reasoning-replay primitive (M2) lets users see the prompt, tools called, and rule text behind any decision. |
| Data minimisation | closegate stores only what's needed for matching + audit; the Decimal-string canonical form avoids inadvertent precision-leak side channels. |

## Crypto & MiCA (EU markets in crypto-assets)

closegate's currency registry includes ETH (18dp), BTC (8dp), USDC (6dp).
Adopters operating MiCA-regulated products should add their custodian and
settlement-account schemas via `chart_of_accounts.json` and tag those accounts
`sensitivity=forced_human` so the gate routes them to T2/T3 by default.

## What closegate explicitly does *not* do

- It is not an ERP. It does not own your general ledger of record.
- It is not an ingestion platform. It defines an `IngestionAdapter` contract
  and ships reference adapters; it expects you to pull data from your existing
  systems.
- It is not a SOC 2 attestation. The library is open-source and unattested;
  your *deployment* of closegate, with your operating context, is what gets
  audited.
- It does not produce regulatory filings (10-K, 10-Q, IRS forms). It produces
  the gated, audited substrate from which your filing process can draw.

## Reusing this document

This file is licensed under the same OSS license as the framework. Adopters
are encouraged to fork it, replace the example tables with their actual
deployment evidence, and hand it to their external auditor as part of the
audit walkthrough package.
