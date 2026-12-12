---
title: What SOC 2 controls cover LLM tool use in finance close?
description: SOC 2 Trust Services Criteria CC6 (logical access), CC7 (system operations), CC4 (monitoring), and CC5 (control activities) all apply to LLM agents calling tools in finance close. closegate maps to these explicitly.
schema_type: FAQPage
faq:
  - question: What SOC 2 controls cover LLM tool use in finance close?
    answer: SOC 2 Trust Services Criteria CC6.1–CC6.3 (logical access), CC7.1–CC7.5 (system operations), CC4.1–CC4.2 (monitoring), and CC5.1–CC5.3 (control activities) apply directly to LLM agents calling tools in finance close. closegate maps to these in COMPLIANCE.md — the policy gate enforces CC6 (logical access tier-routing), the audit log satisfies CC7 (change management with verbatim policy citation), and the four-dimension eval harness is the CC4 monitoring activity.
---

# What SOC 2 controls cover LLM tool use in finance close?

<div class="answer-box" markdown>
**Four sections of the SOC 2 Trust Services Criteria apply directly.**
CC6 (Logical and Physical Access Controls) → the policy gate's tier
routing + SoD enforcement. CC7 (System Operations) → the append-only
audit log + change management. CC4 (Monitoring Activities) → the
four-dimension eval harness running on every PR. CC5 (Control Activities)
→ the explicit FSM transitions + materiality thresholds. closegate maps
to these in [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md).
</div>

## The four sections, in detail

### CC6 — Logical and Physical Access Controls

| Criterion | closegate evidence |
|---|---|
| **CC6.1** (logical access) | Per-actor identity bound at MCP connection time. `actor_id` recorded on every audit row. |
| **CC6.2** (registration / authorization) | Actor table maps every identity to a `kind` (`human`, `llm`, `engine`). Tier model refuses high-tier actions from `llm` actors. |
| **CC6.3** (modify / remove access) | Identity changes are audited; deactivating an actor doesn't retroactively invalidate past logs. |

### CC7 — System Operations

| Criterion | closegate evidence |
|---|---|
| **CC7.1** (vulnerability monitoring) | Adversarial dimension of the eval harness runs on every PR. |
| **CC7.2** (anomaly detection) | `recon://anomalies` MCP resource surfaces signals; aged-exception sweeper escalates orphan items. |
| **CC7.3** (incident management) | [Incident playbook](../operations/incident-playbook.md) for audit-trail break, gate misroute, etc. |
| **CC7.4** (change management) | `policy.yaml` schema versioning + the [migrate codemod](../about/versioning-and-deprecation.md). |
| **CC7.5** (data integrity) | SQLite `BEFORE UPDATE` / `BEFORE DELETE` triggers on `audit_events`; Decimal-end-to-end on amounts. |

### CC4 — Monitoring Activities

| Criterion | closegate evidence |
|---|---|
| **CC4.1** (ongoing evaluations) | Four-dimension eval harness — matching accuracy, policy enforcement, adversarial robustness, latency — runs continuously. |
| **CC4.2** (deficiency communication) | Eval regressions fail CI; statistical-parity drift on fixtures fails CI. |

### CC5 — Control Activities

| Criterion | closegate evidence |
|---|---|
| **CC5.1** (control selection) | Tier model is the documented control. Each tier carries explicit gate predicates. |
| **CC5.2** (technology-related controls) | Policy gate code is open-source; auditor can read the rule evaluation. |
| **CC5.3** (policy + procedure deployment) | `policy.yaml` is the policy artifact; migrations preserve history. |

## What "evidence" looks like in practice

For a SOC 2 Type 2 audit, an examiner samples a population of events and
asks the auditee to demonstrate the control operated. For closegate:

1. **Pull N transactions** from the audit log (`closegate-engine query`).
2. **For each**, the audit row contains: `actor_id`, `event_type`,
   `before_state`, `after_state`, `rationale`, `payload_json`, and a JSON-
   pointer to the policy rule that applied.
3. **Re-run the gate** with the same inputs (`reasoning_replay` tool).
   The decision matches the recorded one byte-for-byte.

That's the control evidence. No paper trail; just deterministic replay.

## Sample PBC list

The auditor will ask for a [Prepared-By-Client (PBC) list](../for-auditors/sample-pbc-list.md).
closegate ships a starter PBC for AI-agent-driven finance close — copy it,
edit your control IDs, hand it to the audit team.

## Citations

- [AICPA SOC 2 Trust Services Criteria 2017 (as amended 2025)](https://www.aicpa.org/)
- [NIST AI Risk Management Framework 1.0](https://www.nist.gov/itl/ai-risk-management-framework)
- [PCAOB AS 2110 — Identifying and Assessing Risks of Material Misstatement](https://pcaobus.org/oversight/standards/auditing-standards)
- [SOX Section 404 — Internal Controls](https://www.sec.gov/about/laws/soa2002.pdf)

## Related

- Full control mapping: [control mapping (detailed)](../for-auditors/control-mapping-detailed.md)
- [SOC 2 readiness](../about/soc2-readiness.md)
- [Audit-trail requirements](audit-trail-for-ai-reconciliation.md)
- [`COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) — the full control matrix
