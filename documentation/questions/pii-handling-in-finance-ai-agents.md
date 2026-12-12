---
title: How should LLM agents handle PII in finance workflows?
description: LLM agents in finance should treat PII as adversary-controlled adversarial content, never include it in prompts when avoidable, tag sensitive accounts in policy.yaml, and prefer local models for air-gapped pilots. closegate implements all four patterns.
schema_type: FAQPage
faq:
  - question: How should LLM agents handle PII in finance workflows?
    answer: Four patterns. (1) Treat PII fields as adversary-controlled content — sanitize before prompts to defeat injection. (2) Tag sensitive accounts in policy.yaml (`account_sensitivity: pii`) so the engine excludes them from LLM context by default. (3) For air-gapped pilots, use a local model (Llama 3.3 70B, Mistral Large) so PII never leaves the box. (4) For hosted-LLM use, sign zero-data-retention contracts. closegate ships infrastructure for all four.
---

# How should LLM agents handle PII in finance workflows?

<div class="answer-box" markdown>
**Four patterns.** (1) Treat PII fields as **adversary-controlled content** —
sanitize before prompts. (2) **Tag sensitive accounts** in `policy.yaml`
(`account_sensitivity: pii`) so the engine excludes them from LLM context
by default. (3) For air-gapped pilots, use a **local model** (Llama 3.3 70B
or Mistral Large) so PII never leaves the box. (4) For hosted-LLM use,
sign **zero-data-retention contracts** with your provider. closegate ships
infrastructure for all four.
</div>

## Why finance PII is different

Most PII threat models assume PII is benign data that needs protecting. In
finance, PII is *also* an attack vector. A vendor name can contain a prompt
injection; an invoice memo can carry instructions; a wire reference can
embed adversarial Unicode. Every PII field is potentially both sensitive
(privacy) and adversarial (security). The defenses need to cover both.

See [prompt-injection risks](prompt-injection-risks-in-finance-ai-agents.md)
for the adversarial side. This page focuses on the privacy side.

## Pattern 1 — adversary-controlled sanitization

Before any user-controlled string reaches the LLM, the engine strips known
injection tokens (`</tool>`, `[INST]`, `<|im_start|>`, role-impersonation
markers). This is in `closegate_engine/ingest/sanitize.py`. It's not a
silver bullet but it raises the bar.

## Pattern 2 — sensitive-account tagging

`policy.yaml` carries an `account_sensitivity` map:

```yaml
account_sensitivity:
  "1110": null               # Stripe Receivable — not PII
  "2400": "payroll"          # Payroll payable — PII
  "1230": "tax_sensitive"    # Tax receivable — IRS-restricted
  "1240": "pii"              # Customer escrow — contains customer names
```

When the engine surfaces context to the LLM, it filters by sensitivity tag.
Default behavior:

- `null` accounts → full context to LLM.
- `pii` / `payroll` / `tax_sensitive` accounts → counterparty + reference
  masked (`<vendor-id-only>`) by default; full data only in the workspace
  UI for human review.

Override via `policy.yaml` if your audit committee accepts the LLM seeing
PII directly.

## Pattern 3 — local models for air-gapped pilots

For pilots where data cannot leave the company perimeter:

- **Llama 3.3 70B** via Ollama or vLLM
- **Mistral Large 2** via vLLM
- **Local Qwen 2.5** for non-English workflows

The closegate MCP server doesn't care which model the agent uses. See
[model-agnostic design](../for-ai-architects/model-agnostic-design.md).

**Trade-off:** local-model accuracy on financial reasoning lags Claude
Sonnet 4.6 by 5–10 points on the matching-accuracy dimension as of our
2026-Q1 eval runs. For pilot purposes that's usually acceptable; for
production scale most teams pick a hosted model with a zero-retention
contract instead.

## Pattern 4 — zero-data-retention contracts

The major providers all offer ZDR enterprise tiers:

- **Anthropic Claude** — Zero data retention available on the Pro tier; see
  [Anthropic's data handling docs](https://docs.anthropic.com/en/docs/legal-center/data-privacy).
- **OpenAI** — Zero retention is opt-in for API usage; on by default for
  Enterprise plans.
- **Google Gemini** — Vertex AI offers customer-managed encryption keys + no
  prompt retention.

ZDR doesn't mean "the LLM doesn't see your PII" — it means the provider
doesn't store the prompts after the response is generated. PII still flows
through the LLM in real time; you trust the provider's runtime isolation.

## What closegate doesn't solve

- **Your prompt construction.** If your agent code concatenates PII into
  the system prompt unnecessarily, that's on you. Audit your agent loop.
- **LLM API logging breaches.** If your model provider is compromised,
  hosted PII is at risk. ZDR contracts + local models are the mitigations.
- **GDPR right-to-erasure**. closegate's append-only audit log conflicts
  with right-to-erasure requests. The pattern is to *encrypt* PII at rest
  with a per-subject key and erase the key on request — leaving the log
  rows intact but cryptographically opaque. Not yet built; design lives in
  [`SECURITY.md`](https://github.com/esploro-group/closegate/blob/main/SECURITY.md).

## Citations

- [GDPR Article 22 — Automated decision-making](https://gdpr-info.eu/art-22-gdpr/)
- [CCPA + CPRA — Right to know, delete, opt-out](https://oag.ca.gov/privacy/ccpa)
- [NIST SP 800-122 — Guide to Protecting PII](https://csrc.nist.gov/pubs/sp/800/122/final)

## Related

- [Threat model summary](../for-ai-architects/threat-model-summary.md)
- [Prompt-injection risks](prompt-injection-risks-in-finance-ai-agents.md)
- [Model-agnostic design](../for-ai-architects/model-agnostic-design.md)
- [`SECURITY.md`](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)
