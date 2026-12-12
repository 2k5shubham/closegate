---
title: closegate AI risk register impact — board + audit-committee framing
description: How closegate changes the AI-risk-register conversation a CFO faces from the audit committee, board, and CISO — with controls mapped to standard risk categories.
---

# Risk register impact

<div class="answer-box" markdown>
**Adopting closegate changes the AI-risk-register conversation a CFO faces** from the
audit committee, board, and CISO. Instead of "we trust manual review", the policy gate
refuses LLM-generated state changes server-side; the append-only audit log records
verbatim rule text; the eval harness catches behavioral regressions. This page is the
framing your CFO can use in the next risk-register review — with closegate's controls
mapped row-by-row to standard risk taxonomies.
</div>

## The conversation that's already happening

Sometime in the last 12 months, your audit committee or board asked
something like:

> "What's our policy on AI in financial systems?"

If the answer was "we don't use AI in financial systems," that's no
longer credible — your competitors do, your auditors do, and your
own team is using ChatGPT to draft journal-entry memos whether you
sanctioned it or not.

The right answer is a written AI risk register entry that names the
specific systems, the specific controls, and the specific residual
risks. closegate gives you the controls that make this entry
defensible.

## The standard AI risk register entry — without closegate

Most organizations write something like:

> **Risk:** AI-augmented decisions in financial reporting may
> produce errors that aren't traceable to a specific human or
> control.
>
> **Likelihood:** Medium (LLMs are stochastic and fallible)
>
> **Impact:** High (financial-reporting errors are SOX-relevant)
>
> **Mitigation:** Manual review of all AI-suggested entries.
>
> **Residual risk:** Medium-high (manual review is not consistently
> applied; bypass attempts are not detectable; audit reconstruction
> is impossible)

This entry passes the board's first-look test but fails the
auditor's second-look test. There's no specific control; "manual
review" is policy, not enforcement.

## The same entry — with closegate

> **Risk:** AI-augmented decisions in financial reporting may
> produce errors that aren't traceable to a specific human or
> control.
>
> **Likelihood:** Medium → **Low** (the policy gate refuses LLM-
> generated state changes server-side regardless of the LLM's
> output)
>
> **Impact:** High (unchanged — financial-reporting errors are SOX-
> relevant)
>
> **Mitigation:** Three layers, all enforced in code:
>   - Policy gate (`closegate_policy`) refuses any state change
>     above materiality without distinct-human approval
>   - Append-only audit log (SQLite triggers) records verbatim
>     policy rule text on every blocked or routed decision
>   - Continuous evaluation harness (`make eval`) catches
>     behavioral regressions before deployment
>
> **Residual risk:** **Low** (gate runs server-side and reads no
> prompt; LLM cannot impersonate human; audit reconstruction is one
> SQL query)

This entry passes both the first-look board test and the second-look
auditor test. The control isn't "we promise to review" — it's
"the system refuses".

## Mapping closegate's controls to the risk-register language

If you use a structured risk taxonomy (CIS, NIST, ISO 27005, etc.),
the closegate controls map cleanly:

| Risk category | Specific risk | closegate control | Code reference |
|---|---|---|---|
| Identity & access | LLM impersonates human approver | Identity bound to MCP transport, not tool parameter | `closegate_engine.mcp_server.auth.resolve_actor` |
| Identity & access | Single actor approves their own work | SoD enforced at gate + FSM levels | `closegate_policy.gate.Policy.gate` + `closegate_policy.fsm.match.MATCH_FSM` |
| Data integrity | Audit log tampered after the fact | SQLite BEFORE UPDATE/DELETE triggers | `packages/closegate_engine/.../store/schema.sql:audit_no_update` |
| Data integrity | Float precision loss in monetary calculations | Decimal end-to-end + FloatOperation trap | `closegate_policy.money.Money` |
| Data integrity | Stale FX rates silently produce wrong USD-equivalent | Per-decision model + FX-rate audit logging; eval-harness regression detection | `closegate_engine.engine.matchers.base.to_usd` |
| Operational | Mid-transaction crash leaves half-committed state | Atomic txn primitive (gate + state + audit + outbox in one transaction) | `closegate_policy.txn.atomic` |
| Operational | Concurrent writers corrupt state | Advisory single-writer lock + WAL mode | `closegate_policy.locks.advisory` |
| Operational | Aged exceptions go unaddressed | Sweeper escalates per policy threshold | `closegate_engine.workers.aged_exception` |
| Operational | External-system side-effects fire on rollback | Outbox pattern (events queued in-transaction; worker dispatches after commit) | `closegate_engine.workers.outbox` |
| Compliance | Material decisions can't be reconstructed for audit | Glass-box reasoning replay (model + prompt + tools + data + rules + actor + rationale recorded per decision) | `closegate_engine.store.repos.AuditRepo.write` |
| Compliance | Policy changes evade review | `policy.yaml` is a git-tracked file; PR review + audit-committee approval | `policy.yaml` (your repo) |

For each row your CFO can point at code (or PR review) — not policy
documentation that may or may not be followed.

## The conversation with your CISO

CISOs care about three things in an AI-risk-register entry:

### 1. Identity attribution

Every privileged action must be attributable to a specific principal.
SOC 2 CC6.1; the foundation everything else builds on.

closegate's answer: **per-actor identity, transport-bound**. See
[Segregation of duties](../concepts/segregation-of-duties.md).

### 2. Tamper-evident logging

Audit evidence that an attacker (internal or external) cannot quietly
modify. PCAOB AS 1215; foundational for SOX.

closegate's answer: **SQLite append-only triggers + recommended
immutable cold-storage backups + (M5) hash-chained cross-process
attestation**. See [Audit trail](../concepts/audit-trail.md).

### 3. Detection + response

The ability to know when something goes wrong and respond. SOC 2 CC7.

closegate's answer: **every gate decision is recorded with verbatim
rule text; every bypass attempt is its own audit row; nightly eval
harness catches behavioral regressions**. See [Concurrency
model](../for-engineers/concurrency-model.md) for the recovery story.

## The conversation with your audit committee

Audit committees ask different questions. Three frame the
conversation:

### "How do we know the AI is following policy?"

Because the policy isn't AI-interpretable. It's a YAML file the gate
reads at startup. The LLM has no tool that writes to it. Every
blocked event quotes the rule that fired, verbatim. Read 25 random
audit rows from any period and you've sampled the control.

### "How do we know if there's been a breach?"

Three signals:

- The eval harness fails (a control regressed)
- The audit-verify CLI fails (someone tampered with the log)
- The dead-letter queue fills (downstream systems are rejecting
  events)

All three are CI-monitorable. SOC 2 CC7.2 requires this; closegate
gives you the building blocks.

### "What's the worst case?"

The honest answer is: a determined attacker with database access
could copy `recon.db`, modify it offline (the in-process triggers
don't help against offline tampering), and replace it. closegate's
mitigation is operational — daily snapshots to immutable cold
storage; CI-driven SHA-256 comparison of live vs backup. Hash-
chained audit (M5) is the cross-process answer.

The worst case is no worse than your current ERP or general ledger
under the same threat model.

## Recommended cadence

Once closegate is in production, the AI risk register entry should
be refreshed:

- **Quarterly** — review materiality threshold against current
  reporting size; review eval-harness pass rates; review dead-letter
  queue
- **On model upgrade** — re-run eval; document any behavior changes;
  if material, re-approve via audit committee
- **On `policy.yaml` change** — PR review process; audit-committee
  signoff for material changes
- **Annually** — full review with external auditor as part of SOC 2
  / ISO 27001 / SOX audit

## Where to go next

- [Pitch deck](pitch-deck.md) — the higher-level CFO story
- [Total cost of ownership](total-cost-of-ownership.md) — the budget
  side of the conversation
- [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) — the full control mapping
- [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) — the threat model
- [For auditors: one-pager](../for-auditors/one-pager.md) — the
  artifact to hand to external auditors
