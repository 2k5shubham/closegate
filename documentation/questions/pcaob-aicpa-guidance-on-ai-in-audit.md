---
title: What's the PCAOB / AICPA guidance on AI in audit workflows?
description: PCAOB AS 2110 and AICPA SOC 2 + ASC 326 + SAS 145 all apply to AI-augmented audit. Headline requirements — risk assessment for automated tools, walkthrough evidence of AI controls, monitoring activities, deficiency communication. closegate maps to all four.
schema_type: FAQPage
faq:
  - question: What's the PCAOB / AICPA guidance on AI in audit workflows?
    answer: PCAOB AS 2110 (risks of material misstatement, including automated-tool risks), AICPA SOC 2 Trust Services Criteria (especially CC4 monitoring + CC6 logical access), ASC 326 (CECL — AI-driven loss estimation), and SAS 145 (risk assessment for IT-driven controls) all apply. Headline requirements — risk assessment of any automated tool, walkthrough evidence of how it operates, monitoring activities to detect deficiencies, and deficiency communication. closegate's compliance mapping covers all four with explicit citations.
---

# What's the PCAOB / AICPA guidance on AI in audit workflows?

<div class="answer-box" markdown>
**Four standards apply directly.** PCAOB AS 2110 (risks of material
misstatement, including automated-tool risks). AICPA SOC 2 Trust Services
Criteria (especially CC4 monitoring + CC6 logical access). ASC 326 / CECL
(AI-driven loss estimation). SAS 145 (risk assessment for IT-driven
controls). Headline requirements — risk-assess the automated tool,
walkthrough how it operates, monitor for deficiencies, communicate them.
closegate's
[`COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
maps to all four with explicit citations.
</div>

## The four standards, decoded

### PCAOB AS 2110 — Risks of Material Misstatement

What it says: the auditor must understand and assess risks of material
misstatement, including risks arising from automated tools.

closegate's evidence:

- **Risk assessment artifact** — the four-dimension eval harness IS the
  risk assessment, run continuously. Specifically, the policy-enforcement
  dimension measures whether the gate's controls are operating.
- **Walkthrough script** — `documentation/for-auditors/walkthrough-script.md`
  is a 60-minute walkthrough designed for an AS 2110 walkthrough.

### AICPA SOC 2 — Trust Services Criteria

What it says: continuous monitoring, logical access controls, change
management, system operations, and risk mitigation.

closegate maps explicitly to CC4 (monitoring), CC6 (logical access),
CC7 (system operations). See [SOC 2 controls for LLM tool use](soc-2-controls-for-llm-tool-use.md)
for the full crosswalk.

### ASC 326 / CECL — Current Expected Credit Losses

What it says: financial institutions must use forward-looking models
(often AI/ML) to estimate credit losses, with controls over the model
inputs, training data, and outputs.

closegate doesn't ship a credit-loss model, but the *control framework*
generalizes. Model inputs → tier-routed tool calls; training data →
audit-logged provenance; outputs → HITL approval for material decisions.
The pattern transfers.

### SAS 145 — Risk Assessment Procedures for IT Controls

What it says (replaces SAS 122 for non-public-company audits): the
auditor must assess inherent risk and control risk separately, including
the risk profile of IT-dependent controls.

closegate's evidence: the [control mapping](../for-auditors/control-mapping-detailed.md)
distinguishes inherent risks (LLM hallucination, prompt injection) from
control risks (gate misconfiguration, audit-log tampering), and shows
the mitigation for each.

## What an auditor will ask for

Based on the 2025–2026 wave of AI-audit-readiness engagements, the
common PBC list:

1. **Policy artifact.** `policy.yaml` + version history.
2. **Tier matrix.** Which tools route at which tier; the mapping must
   be evident in `mcp/server.json` and verified at runtime.
3. **Audit log sample.** N rows for a representative period, with
   `rationale` and `payload_json` legible.
4. **Walkthrough evidence.** Demonstrate the gate refusing a known
   SoD violation. closegate's `reasoning_replay` tool does this on demand.
5. **Eval results.** Most recent four-dimension eval run + the baseline
   manifest. Drift between them is a finding.
6. **Vendor due-diligence.** For hosted LLMs, the provider's SOC 2 Type 2
   report. closegate ships zero hosted dependencies — your LLM choice.

closegate ships a sample PBC: [for-auditors/sample-pbc-list.md](../for-auditors/sample-pbc-list.md).

## Material changes since 2024

The 2024-2026 PCAOB and AICPA emerging-issues commentaries highlighted:

- **AI risk is a separate inherent risk category.** Auditors should not
  bundle it with general IT risk.
- **Continuous monitoring evidence** is now the expected baseline for
  ML/AI-driven controls. Quarterly point-in-time tests are insufficient.
- **Source-of-truth provenance** — when an AI agent makes a decision,
  the auditor wants to see the *source data*, the *prompt*, the *output*,
  and the *rule applied* — all four. closegate's `audit_events` carries
  all four.

Watch the PCAOB's [Standards-Setting agenda](https://pcaobus.org/oversight/standards-setting)
and AICPA's [Auditing Standards Board](https://us.aicpa.org/research/standards/auditstandards)
for further guidance updates.

## Citations

- [PCAOB AS 2110 — Identifying and Assessing Risks of Material Misstatement](https://pcaobus.org/oversight/standards/auditing-standards/details/AS2110)
- [AICPA SOC 2 Trust Services Criteria](https://www.aicpa.org/)
- [ASC 326 — Financial Instruments: Credit Losses](https://asc.fasb.org/Topic&trid=2122674)
- [SAS 145 — Understanding the Entity and Its Environment](https://www.aicpa-cima.com/resources/landing/audit-and-attest-standards-board)
- [PCAOB Spotlight: Auditing Considerations Related to AI, May 2024](https://pcaobus.org/)

## Related

- [Auditor one-pager](../for-auditors/one-pager.md)
- [Control mapping (detailed)](../for-auditors/control-mapping-detailed.md)
- [SOC 2 controls for LLM tool use](soc-2-controls-for-llm-tool-use.md)
- [Audit-trail requirements](audit-trail-for-ai-reconciliation.md)
- [`COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
