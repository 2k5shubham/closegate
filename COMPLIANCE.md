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
| **CC1.1–CC1.5** Control environment — *commitment to integrity, board oversight, structured authorities* | Every tool callable from the gate is registered via the `@register_tool` decorator with an explicit tier; unregistered tools fail-safe to T2. This is the codified "authorities & responsibilities" matrix an auditor reads instead of an org chart. → `packages/closegate_policy/src/closegate_policy/tiers.py:99-132` (`register_tool`), `packages/closegate_policy/src/closegate_policy/tiers.py:43-72` (`Tier` enum + `requires_human` / `requires_dual_approval`). |
| **CC2.1–CC2.3** Communication & information — *verbatim rule text surfaced to users + auditors* | Every gate decision attaches the verbatim policy rule text and JSON-pointer source to the `payload_json`. → `packages/closegate_policy/src/closegate_policy/gate.py` (gate decision construction), `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-67` (`audit_events.payload_json`). |
| **CC4.1** Monitoring — *evaluating the design and operating effectiveness of controls* | The eval harness (`make eval`) is itself a continuous monitoring control: matching accuracy, policy enforcement, adversarial robustness, latency. Reports persist as evidence. The M7 `closegate-engine soc2-monitor` CLI + nightly GH Actions workflow (`.github/workflows/soc2-monitor-nightly.yml`) wrap the deterministic dimensions into a SOC 2 Type 2 monitoring artifact (`soc2-monitor.json`, retained 365 days). → `eval/runner.py`, `eval/dimensions/*.py`, `packages/closegate_engine/src/closegate_engine/soc2.py` (`evaluate_monitor`). |
| **CC4.2** Monitoring — *evaluation of identified deficiencies* | Drift detection in the eval harness recomputes fixtures and flags regressions against the baseline manifest; outbox dead-letter rows write a permanent `OUTBOX_DEAD_LETTER` audit row so unattended side-effect failures cannot vanish silently. The M7 monitor CLI exits non-zero on regression + posts to `CLOSEGATE_SLACK_HOOK` so deficiencies are communicated automatically. → `eval/regenerate.py`, `packages/closegate_engine/src/closegate_engine/workers/outbox.py:51` (`DEAD_LETTER_EVENT_TYPE`), `packages/closegate_engine/src/closegate_engine/workers/outbox.py:277` (`_write_dead_letter_audit`), `packages/closegate_engine/src/closegate_engine/soc2.py` (`post_to_slack`), `docs/SOC2_OPERATING_PROCEDURES.md` (escalation tree). |
| **PBC bundle (auditor-driven)** | `closegate-engine audit-evidence-export --since … --until … --out evidence.zip` produces the 7-file SOC 2 PBC bundle (audit-event sample, actors, dead-letter outbox events, policy.yaml versions, eval runs, sweeper runs, README with TSC mapping). Pure read-only over local SQLite + git; no network. → `packages/closegate_engine/src/closegate_engine/soc2.py` (`build_evidence_bundle`, `write_evidence_zip`), `documentation/for-auditors/type-2-evidence-package.md`. |
| **CC5.1** Control activities — *selects + develops controls to mitigate risk* | Tier model + per-entity policy overrides decide which controls apply on a given action; FSMs codify the legal state-machine for each workflow so an auditor can read a single file to learn what's allowed. → `packages/closegate_policy/src/closegate_policy/tiers.py:43-72`, `packages/closegate_policy/src/closegate_policy/gate.py:157` (`_effective_materiality`), `packages/closegate_policy/src/closegate_policy/fsm/*.py` (7 workflow FSMs incl. `match.py`, `approval.py`, `exception.py`, `period_close.py`, `payment_run.py`, `ingestion_job.py`, `workflow_run.py`). |
| **CC6.1** Logical access security — *each user is uniquely identifiable, privileged actions are attributable* | Per-actor identity (`Actor.id`, `Actor.kind` ∈ {human, engine, llm}). Identity is bound to the HTTP transport (header, OIDC, or subclassed backend), not accepted as a tool parameter. → `packages/closegate_agent/src/closegate_agent/auth/middleware.py` (request-level enforcement), `packages/closegate_agent/src/closegate_agent/auth/oidc.py` (OIDC backend), `packages/closegate_agent/src/closegate_agent/auth_backend.py:98-186` (`HeaderTrustBackend` incl. `CLOSEGATE_HEADER_TRUST_HEADER` env override). |
| **CC6.2** Authorization — *prior to issuing system credentials, registers each user* | Actors are upserted on first contact with a verified identity claim from the transport layer; no anonymous calls. → `packages/closegate_agent/src/closegate_agent/auth/middleware.py` (resolves the actor before any tool dispatch). |
| **CC6.3** Logical access removal — *credential revocation* | Actor records support deactivation; the gate refuses transitions for inactive actors. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:11-16` (`actors` table). |
| **CC7.2** Detection — *detect and respond to security events* | Every blocked event records a `POLICY_VIOLATION` audit row with verbatim rule text + JSON-pointer source. Rejected adversarial-prompt attempts append a permanent record. → `packages/closegate_policy/src/closegate_policy/gate.py` (decision builder), `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-67` (`audit_events`). |
| **CC7.3** Response — *evaluate, contain, and remediate* | The exception lifecycle FSM takes detected exceptions through assignment → investigation → resolution / dismissal / escalation, with SoD enforcement and auditable dual-human resolution at the manager-escalation step. → `packages/closegate_policy/src/closegate_policy/fsm/exception.py`. |
| **CC7.5** System operations — *anomalies are responded to via a defined process* | `audit_events` is append-only via SQLite `BEFORE UPDATE` / `BEFORE DELETE` triggers that raise `ABORT`. Tamper attempts cannot succeed. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-76` (schema + `audit_no_update` + `audit_no_delete` triggers). |
| **CC8.1** Change management — *changes to infrastructure, data, software, and procedures* | The deprecation policy commits to a documented removal cadence; the migration codemod rewrites `policy.yaml` files between schema versions deterministically so deployers don't hand-edit. → `docs/DEPRECATION.md`, `packages/closegate_policy/src/closegate_policy/migrations.py`. |
| **CC9.2** Risk mitigation — *vendor and business-partner risk* | T3 transitions (e.g. period-close reopen, payment-run dispatch) require two distinct human actors. The agent loop cannot satisfy T3 alone. → `packages/closegate_policy/src/closegate_policy/fsm/period_close.py`, `packages/closegate_policy/src/closegate_policy/fsm/payment_run.py`, `packages/closegate_policy/src/closegate_policy/tiers.py:68-72` (`requires_dual_approval`). |
| **A1.1** Availability — *meets its commitments / requirements* | The recovery sweeper restarts stalled FSM runs that crashed mid-transition; it idempotently re-enters the saga and is bounded by `max_attempts`. → `packages/closegate_engine/src/closegate_engine/workers/recovery_sweeper.py`. |
| **C1.x** Confidentiality — *protects information designated as confidential* | Data minimisation: closegate stores only what's needed for matching + audit; Decimal-string canonical form avoids inadvertent precision-leak side channels. → `packages/closegate_policy/src/closegate_policy/money.py` (canonical Decimal storage, no float ingress). |
| **PI1.1** Processing integrity — *processing is complete, valid, accurate, timely, and authorized* | Money is end-to-end `Decimal` (canonical string at rest, `Decimal` in memory, no `float` arithmetic); business calendars are pluggable per-region adapters so date arithmetic doesn't silently disagree on weekends or holidays. → `packages/closegate_policy/src/closegate_policy/money.py` (Decimal pipeline, quantize modes), `packages/closegate_policy/src/closegate_policy/calendar.py` (calendar adapters). |

## NIST AI Risk Management Framework — Agentic Profile (CSA, 2026)

| Profile element | What closegate does | Where in code |
|---|---|---|
| **Reversibility tier classification** | Every tool, FSM transition, and gate decision is tagged with a tier: T0 read-only/propose, T1 reversible, T2 reversible+above-materiality requires HITL, T3 irreversible requires dual-HITL. | → `packages/closegate_policy/src/closegate_policy/tiers.py:43-72` (`Tier` enum), `packages/closegate_policy/src/closegate_policy/fsm/*.py`. |
| **Per-agent identity with accountable human owner** | Actor records distinguish `human`, `engine`, `llm`. LLM actors bind to a session ID; the session in turn binds to a human owner via the transport. | → `packages/closegate_engine/src/closegate_engine/store/schema.sql:11-16` (`actors` table), `packages/closegate_agent/src/closegate_agent/auth/middleware.py` (transport-bound resolution). |
| **HITL on irreversible actions** | T3 transitions (e.g. period-close `reopen`) require two distinct human actors. The agent loop never satisfies T3 alone. | → `packages/closegate_policy/src/closegate_policy/fsm/period_close.py`, `packages/closegate_policy/src/closegate_policy/tiers.py:68-72` (`Tier.T3.requires_dual_approval`). |
| **Tamper-evident logging** | `audit_events` table has `BEFORE UPDATE` and `BEFORE DELETE` triggers that raise `ABORT`. Records are insert-only by SQLite contract. (Hash-chaining is on the M5 roadmap.) | → `packages/closegate_engine/src/closegate_engine/store/schema.sql:70-76` (`audit_no_update`, `audit_no_delete`). |
| **Model card + evidence binding** | Every gate decision logs the model version and prompt template hash via `payload_json`. (Full hash-chained evidence binding is M5.) | → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-67` (`audit_events.payload_json`). |

## PCAOB AS 1215 — Audit documentation

| Requirement | What closegate does |
|---|---|
| Documentation of audit evidence | `audit_events` is permanent (append-only via triggers); records carry actor, event_type, before/after state, rule_text + rule_source, and a free-form `payload_json`. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-76`. |
| Retention | The schema imposes no TTL; deployers should configure backup/archival to meet the financial-services 7-year norm. |
| Reconstruction | The `recon://audit` MCP resource and `closegate-engine audit verify` CLI replay any historical period's gate decisions. The combination of stored model version + rule text + prompt template hash + tool input snapshot lets an auditor reconstruct what the AI acted on. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-76` (audit row shape). |

## SOX 404 — Internal controls over financial reporting (US public companies)

| Control | What closegate does |
|---|---|
| **Segregation of duties** | The defining check in `policy.gate(...)`. SoD applies at three levels: (a) match-confirm requires `proposer.id ≠ confirmer.id`, (b) approval envelopes require `requires_distinct_actor=True`, (c) period reopen requires `requires_distinct_human=True`. → `packages/closegate_policy/src/closegate_policy/gate.py` (SoD predicate), `packages/closegate_policy/src/closegate_policy/fsm/match.py`, `packages/closegate_policy/src/closegate_policy/fsm/approval.py`, `packages/closegate_policy/src/closegate_policy/fsm/period_close.py`. |
| **Materiality thresholds** | Configured in `policy.yaml` with per-entity override support. Below: T1 auto-confirm OK. Above: T2 — gate routes to HITL with verbatim rule text. → `packages/closegate_policy/src/closegate_policy/gate.py:157` (`_effective_materiality`), `packages/closegate_policy/src/closegate_policy/gate.py:216` (threshold lookup at decision time). |
| **Sensitive-account forced human review** | `chart_of_accounts.json` per pack tags accounts with `sensitivity: forced_human` (e.g. customer funds, intercompany). The gate refuses non-human actors on these. → `packages/closegate_policy/src/closegate_policy/gate.py`. |
| **Mandatory rationale for material overrides** | Above-materiality confirms require non-empty `rationale`; below-materiality auto-confirm rationale is captured in audit but optional. → `packages/closegate_policy/src/closegate_policy/gate.py` (rationale predicate), `packages/closegate_engine/src/closegate_engine/store/schema.sql:62` (`rationale` column). |
| **Audit trail for IT controls testing** | Every gate decision (Allow / RequireHumanApproval / Deny) appends an audit row. Auditors can sample any period and replay every decision. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-76`. |

## Sales tax & jurisdictional rounding (state-level)

| Concern | What closegate does |
|---|---|
| Per-line vs invoice-total rounding | The choice is configurable per filer in `policy.yaml`. Each invoice persists which mode was used so a state auditor can verify consistency. → `packages/closegate_policy/src/closegate_policy/money.py` (rounding modes). |
| ROUND_HALF_UP for IRS reports | `closegate_policy.money.Money.quantize(places, mode='half_up')` adapter supplies the IRS Pub 17 convention. Default is `ROUND_HALF_EVEN` (GAAP/IFRS-aligned). → `packages/closegate_policy/src/closegate_policy/money.py`. |
| Cross-state nexus reasoning | Out of scope for closegate — see Anrok / Avalara / TaxJar for real determinations. closegate consumes their output via the IngestionAdapter contract. |

## EU / GDPR — relevant where applicable

| Concern | What closegate does |
|---|---|
| **Article 22** — automated decision-making with legal effect | Every T2/T3 action requires a human; T0/T1 auto-actions are reversible and auditable. Adopters who process personal data should configure their `policy.yaml` so any account or transaction touching personal data is forced-human (sensitivity=forced_human). → `packages/closegate_policy/src/closegate_policy/tiers.py:43-72` (`Tier.requires_human` / `requires_dual_approval`). |
| Right to explanation | The reasoning-replay primitive (M2) lets users see the prompt, tools called, and rule text behind any decision. → `packages/closegate_engine/src/closegate_engine/store/schema.sql:52-67` (audit `payload_json` stores rule text + tool inputs). |
| Data minimisation | closegate stores only what's needed for matching + audit; the Decimal-string canonical form avoids inadvertent precision-leak side channels. → `packages/closegate_policy/src/closegate_policy/money.py`. |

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
