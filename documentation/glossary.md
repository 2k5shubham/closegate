---
title: closegate glossary — finance vs engineering terms, side by side
description: Every closegate term defined twice — in technology language and in finance/audit language — so controllers, engineers, and auditors can have the same conversation about the same system.
---

# Glossary

<div class="answer-box" markdown>
A **bidirectional translation** between the technology terms closegate uses
and the finance-and-audit terms your team already knows. Designed so a
controller and an engineer can talk about the same system without
translating in their heads. Each term carries a *Tech* definition and a
*Finance* equivalent.
</div>

## Terms

### Actor

**Tech:** A principal — human, engine, or LLM — that takes a state-changing
action. Identified by a prefixed string (`human:alice`, `engine:v1`,
`llm:session-abc`).
**Finance:** A user with permission to change a record. Maps to "preparer",
"approver", "reviewer" in your existing controls language.

### Adapter (ingestion adapter)

**Tech:** A Python class implementing `IngestionAdapter` that pulls data from
an external source (CSV file, Stripe API, NetSuite, etc.).
**Finance:** A connector. Same role as a Codat / Merge.dev integration.

### Agent / agent loop

**Tech:** The Claude-powered conversation loop that calls MCP tools and
surfaces approval envelopes. Driven by `closegate_agent`.
**Finance:** The AI assistant your team chats with. It proposes; humans
approve.

### API

**Tech:** Application programming interface — the set of callable functions
that constitute a system's contract.
**Finance:** No clean equivalent; closest is "the way another system talks to
this system".

### Audit log

**Tech:** The `audit_events` SQLite table, append-only via triggers.
**Finance:** Same word, same meaning. The book of record for every
state-changing action.

### Audit trail

**Tech:** The reconstructable history of decisions for a specific record.
**Finance:** Same word, same meaning. The "show me the history of MATCH-X"
query.

### Auto-confirm

**Tech:** A T1 transition where the engine confirms a match without HITL.
Subject to materiality + sensitivity rules in `policy.yaml`.
**Finance:** "Pre-approved by the system" — the matches your team trusts the
software to handle without review.

### Boundary rounding

**Tech:** The rule that monetary values round at presentation, persistence, or
external handoff — never mid-calculation.
**Finance:** "Don't round in the middle of a calculation" — the IRS Pub 17
"sum at full precision, round only the total" rule, generalized.

### Chokepoint (policy chokepoint)

**Tech:** A single function (`policy.gate`) that every state-changing action
flows through.
**Finance:** A control. The thing that enforces the rule, not just documents
it.

### Clause (policy clause)

**Tech:** A `PolicyClause` record with verbatim rule text + JSON-pointer
source. Returned by the gate on Deny + RequireHumanApproval.
**Finance:** The actual sentence of policy that fired. What your auditor
quotes back at you in the test plan.

### Decimal

**Tech:** Python's `decimal.Decimal` — arbitrary-precision number type.
closegate uses it for all monetary values; never `float`.
**Finance:** Money math done right. The reason your closegate cents always
add up to the dollar.

### Dual-HITL / dual-human

**Tech:** A T3 transition that requires two distinct human actors. FSM enforces
via `requires_distinct_human=True`.
**Finance:** "Maker-checker-approver" with a third human. The standard for
payment runs and reopen-closed-period actions.

### Envelope (approval envelope)

**Tech:** A pending HITL request — a row in the `approvals` table with its
own FSM lifecycle.
**Finance:** An item in your approval queue. Same as the inbox notifications
your existing close tool produces.

### Eval / eval harness

**Tech:** The test suite that scores closegate across four dimensions —
matching accuracy, policy enforcement, adversarial robustness, latency.
**Finance:** Continuous-controls-monitoring. SOC 2 calls this CC4.1.

### FSM (finite state machine)

**Tech:** A declarative model of a record's lifecycle — the legal states +
the transitions between them.
**Finance:** A workflow diagram. Same as the close-process flowchart on the
controller's whiteboard, but enforced in code.

### Gate (policy gate)

**Tech:** The single function every state mutation passes through. Returns
Allow / RequireHumanApproval / Deny.
**Finance:** The control that decides whether an action proceeds. The
"chokepoint" in audit language.

### HITL (human-in-the-loop)

**Tech:** Any T2 or T3 transition that requires a human approver before
state changes.
**Finance:** Manual review, but enforced by the system rather than relying on
your team to remember.

### Idempotency

**Tech:** A property where retrying an operation produces the same result as
running it once. closegate uses idempotency keys to make tool calls safe to
replay.
**Finance:** "If we run this twice, do we get charged twice?" closegate's
answer is no — replays return the prior result.

### LLM (large language model)

**Tech:** Claude, in closegate's reference deployment. The agent that uses
MCP tools.
**Finance:** The AI. Same thing your CFO is asking about in the AI risk
register conversation.

### Materiality

**Tech:** The dollar threshold above which auto-confirm is forbidden.
Configured in `policy.yaml`.
**Finance:** Same word, same meaning. The line above which a number requires
explicit review.

### MCP (Model Context Protocol)

**Tech:** Anthropic's standard protocol for exposing tools to LLM agents.
closegate ships an MCP server; the agent talks to it over HTTP.
**Finance:** No clean equivalent. The closest is "the secure API the AI uses
to do its job". MCP is what makes the LLM's tool calls tractable + auditable.

### Outbox

**Tech:** A queue table for external side-effects (Slack messages, webhooks)
deferred until after the gate transaction commits.
**Finance:** No equivalent. It's an engineering pattern that prevents your
Slack notification from firing on a transaction that ultimately rolled back.

### Policy file (`policy.yaml`)

**Tech:** A YAML file declaring materiality, account sensitivity, hard rules.
The gate reads it at startup.
**Finance:** Your team's controls written down, in a form the system actually
enforces. The artifact your audit committee reviews.

### PROPOSED_MATCH

**Tech:** A match record's state after an LLM or engine proposes it but
before HITL approval.
**Finance:** "Pending review". Same concept, just spelled in caps.

### Reasoning replay (glass-box)

**Tech:** The capability to reconstruct, after the fact, every input + tool
call + rule that produced an AI decision.
**Finance:** The "show me how the AI decided this" capability that auditors
will sample for. Foundational for SOC 2 + NIST AI RMF compliance.

### Reversibility tier

**Tech:** T0 / T1 / T2 / T3 — a four-level classification of how recoverable
an action is. Drives whether HITL is required.
**Finance:** "How serious is this if it goes wrong?" Categorizes actions for
control purposes.

### SoD (segregation of duties)

**Tech:** The rule that proposer and confirmer must be different actors.
Enforced by the gate (rule 2) and by every FSM transition with
`requires_distinct_actor=True`.
**Finance:** Same acronym, same meaning. SOX 404 and SOC 2 CC6.1 both require
this.

### State (record state)

**Tech:** Where a record sits in its FSM lifecycle —
PROPOSED_MATCH, CONFIRMED, REJECTED, etc.
**Finance:** "Status". Same concept; engineers prefer "state" because it
implies the legal-transitions graph.

### T0 / T1 / T2 / T3 (tiers)

**Tech:** Reversibility tiers that drive HITL routing. T0 = read/propose, T1
= reversible-and-below-materiality, T2 = HITL-required, T3 = dual-HITL.
**Finance:** "How much human approval is required". Codifies your existing
review thresholds.

### Tamper-evident

**Tech:** The audit log cannot be modified after the fact. Enforced by SQLite
`BEFORE UPDATE` and `BEFORE DELETE` triggers.
**Finance:** "Read-only after write". The auditor's trust foundation —
records can be added but not changed.

### Tier-route (tier routing)

**Tech:** The gate's behavior of deciding routing (auto vs HITL vs dual-HITL)
based on the tier metadata on the requested action.
**Finance:** "Different rules for different categories of actions". Same
concept as your team's "small approvals vs big approvals vs payments"
escalation matrix.

### Workflow

**Tech:** A reference application built on top of `closegate_policy` —
e.g. reconciliation (M0), AP 3-way match (M3), AR cash app (M4).
**Finance:** Same word, same meaning. A category of work the team does.

### Workflow run

**Tech:** One execution of a workflow against a period. Tracked by the
`workflow_run` FSM (M3 expansion).
**Finance:** "This month's reconciliation" — one specific instance of doing
the work.

---

## Where to go next

- [FAQ](faq.md) — common questions answered
- [What is closegate?](for-finance-teams/what-is-closegate.md) — the
  plain-English overview
- [The policy gate](concepts/the-policy-gate.md) — the chokepoint glossary
  entry expanded
