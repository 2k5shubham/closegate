# Understanding the problem

## What a US finance team actually faces during close

Most US finance teams close monthly across multiple legal entities, multiple
banking + payments rails (Stripe, Mercury, Ramp, Brex, ACH, wires), and
increasingly a long tail of vendor-specific subledgers. Reconciling the
general ledger against sub-ledger / bank feeds is the bottleneck that
swallows close-week:

- **Volume**: thousands of GL postings per close cycle for a Series-A SaaS;
  tens of thousands for a multi-entity holdco; hundreds of thousands for a
  payments processor.
- **Heterogeneity**: bank wires, card networks, payments processors, custody
  providers, payroll feeds, expense platforms — each with its own reference
  shape and timing skew. (See `seeds/saas/`, `seeds/acme/`, `seeds/holdco/`,
  and `seeds/fintech/` for synthetic packs that exercise these patterns.)
- **Tolerance ambiguity**: the same $0.18 difference is "obviously a bank fee"
  for an analyst who has seen it 100 times, and a flag-worthy break for someone
  on their first close. Encoding "obviously" into rules without losing the cases
  that genuinely matter is the job.
- **Audit consequences**: errors carry SOX, audit, and regulatory exposure.
  A control bypass — confirming above materiality without sign-off, mismatching
  proposer and confirmer — is a SOX 302/404 issue and an active exam item for
  external auditors using AI-assisted procedures (PCAOB GenAI Spotlight, 2024).

closegate exists to put an AI agent on this bottleneck *while* preserving
the controls auditors test for. The reference workflow shipped today is
GL ↔ subledger reconciliation; the architecture generalizes to AP 3-way
match (M3), AR cash application, and any other gated finance workflow.

## What this exercise is

Three components, each with explicit pass criteria:

1. **Reconciliation engine** — deterministic matcher with a state machine and
   audit log; runs as an in-memory module the MCP server calls.
2. **MCP bridge** — exposes the engine to LLMs through `Tools` (mutate state)
   and `Resources` (read-only, summarized).
3. **LLM interaction service with HITL controls** — natural language over the
   recon, with materiality gating, segregation-of-duties enforcement, and override
   logging. *Required, not bonus.*
4. **Evaluation harness** — at least three dimensions with depth, run against
   `test_cases.json` plus extended fixtures.

## Success criteria (rubric weighting)

| Area | Weight | What "pass" looks like |
|---|---:|---|
| Architecture & design | 30% | MCP layer cleanly separates Tools/Resources; override policy enforced; production-minded error handling and audit. |
| HITL & financial controls | 25% | Materiality-based confirmation gate; SoD enforced **at the system level, not just documented**; override logging audit-ready. |
| Evaluation rigor | 25% | Real test cases, measurable results, written analysis interpreting the numbers — not raw scores. |
| Communication & walkthrough | 20% | README explains decisions and trade-offs; Loom demonstrates explanation to mixed audience; submission well-organized. |

## The hard rules from the spec

These appear verbatim in `seed/matching_spec.json#/constraint_hard_rules`:

1. *Auto-confirm is NEVER permitted for matches above $10,000, regardless of
   match type or confidence.*
2. *The same agent/process that proposes a match cannot also confirm it
   (segregation of duties).*
3. *All exceptions older than 5 business days must be flagged for escalation
   to the finance controller.*
4. *Matches involving the Treasury - Crypto Custody account (1030) always
   require human review due to on-chain settlement complexity.*

Plus the override policy in `seed/matching_spec.json#/override_policy`:

> When the matching engine proposes a match and the LLM disagrees, the match
> remains in PROPOSED_MATCH state and cannot advance to CONFIRMED. When the
> LLM proposes a match the engine did not find, it enters PROPOSED_MATCH with
> `source='llm'` and requires human confirmation regardless of amount. Human
> review can confirm or reject any proposed match, and that decision is final.

The architecture in this repo treats those rules as the spec they are: parsed
at startup into a typed `MatchingSpec`, embedded verbatim in audit rows, in
the LLM's system prompt, and in policy-violation envelopes — never paraphrased.
See [03-engine-and-policy.md](03-engine-and-policy.md) for the chokepoint
implementation and [adr/0006-verbatim-spec-text.md](adr/0006-verbatim-spec-text.md)
for the discipline.

## What we're explicitly **not** building

Documented up front so reviewers see the trade-offs. Detail in
[07-phases-and-tradeoffs.md](07-phases-and-tradeoffs.md):

- Multi-user authentication. One demo human + LLM-per-session.
- Real-time push (WebSockets/SSE). 5-second polling on the UI.
- Multi-currency FX feeds. Constant 1.10 EUR→USD documented as `fixed_fx_eur_usd`.
- Per-account materiality thresholds. Spec asks for one cap.
- LLM-as-judge for summary quality. Folded into adversarial + override-enforcement.
