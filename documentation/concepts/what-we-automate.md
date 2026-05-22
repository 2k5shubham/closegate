---
title: What closegate automates — the four-tier model (T0-T3)
description: How closegate uses an explicit four-tier model (T0 read-only, T1 reversible, T2 above-materiality HITL, T3 irreversible dual-HITL) to decide what runs without a human and what doesn't.
---

# What we automate (and what we don't)

<div class="answer-box" markdown>
**The single most important question for any finance-AI framework is what runs without a human and what doesn't.** closegate answers it with an explicit four-tier model: T0 read-only/propose runs auto, T1 reversible-below-materiality runs auto with audit, T2 above-materiality or sensitive routes to a single distinct human, and T3 irreversible or systemic actions require dual HITL. Every tool, FSM transition, and gate decision is tagged with a tier; the gate reads the tier and routes accordingly.
</div>

## The four tiers

| Tier | Name | What it means | Default route |
|---|---|---|---|
| **T0** | Read-only / propose | Classify, categorize, summarize, suggest, search, draft. No state mutation. | **Always auto.** Audit-logged, no approval. |
| **T1** | Reversible, below materiality | Mark-as-matched for exact matches under threshold; tag entries; create draft journal entries; assign exception to reviewer. State changes but is undoable in seconds. | **Auto with audit trail.** No human in the loop unless `policy.yaml` overrides. |
| **T2** | Reversible, above materiality (or sensitive account, or low confidence) | Fuzzy/multi-to-one matches; large-amount classifications; touching a sensitive-tier account (customer funds, intercompany); confidence below band. | **HITL required.** LLM proposes via approval envelope; human confirms with a *different* actor identity (SoD enforced). |
| **T3** | Irreversible or systemic | Payment-file generation; ACH submission; period-close lock; journal posting to a closed period; deletion of audit records (forbidden by lint). | **Dual HITL.** Two humans, different actors, both must confirm. The agent can never reach this tier alone. |

This model is drawn directly from the **NIST AI RMF Agentic Profile**
reversibility classification (CSA, December 2025). It is also the
defensible piece of OSS we ship that no commercial vendor does — every
funded competitor builds tier routing privately and treats it as their
compliance moat.

## How tier routing flows through the system

```
LLM agent calls tool  ─►  policy.gate(tool, args, actor)
                                │
                                ├─ tool.tier == T0 ─► allow + audit
                                ├─ tool.tier == T1 ─► allow + audit (unless policy override)
                                ├─ tool.tier == T2 ─► reject with policy_violation envelope
                                │                     │
                                │                     ▼
                                │                 surface in UI approval inbox
                                │                     │
                                │                     ▼
                                │                 different actor confirms ─► gate(retry)
                                │
                                └─ tool.tier == T3 ─► reject; require two distinct human envelopes
```

The agent loop already understands the `policy_violation` response shape.
The UI's approval inbox already surfaces envelopes. The change closegate
makes is to lift the tier from buried matcher code into a **declarative**
property of every tool — `@register_tool(tier=Tier.T2, ...)` — so the gate
can route uniformly.

## The 7 MCP tools shipped today, by tier

| Tool | Tier | Why |
|---|---|---|
| `run_recon_pass` | T0 | Read + propose — auto-confirm happens via a separate engine actor that is itself gated. |
| `propose_match` | T0 | Always lands in `PROPOSED_MATCH`; the eventual confirm is what gets gated. |
| `confirm_match` | T2 | Above materiality + sensitive accounts always escalate to HITL; engine self-confirm of LLM-source matches blocked. |
| `reject_match` | T1 | Reversible (entry returns to UNMATCHED); requires rationale for engine-source matches. |
| `flag_exception` | T1 | Reversible by re-investigation; rationale required. |
| `investigate_exception` | T0 | Read-only near-miss enumeration. |
| `generate_close_summary` | T0 | Aggregation only. |

When AP 3-way match ships in M3, `propose_payment_run` will be T2 and
`submit_payment_run` will be T3 (dual-human approver + payer).

## How developers extend this

There are three ways to add a new behavior to closegate; all three are
tier-gated by construction.

### 1. Add a new MCP tool

```python
from closegate_policy.tiers import Tier, register_tool

@register_tool(
    tier=Tier.T1,
    idempotency_scope="(match_id, version)",
    audit_template="my_new_action",
)
def my_new_action(match_id: str, version: int) -> dict:
    """Reverse a previously confirmed match below materiality."""
    ...
```

The tier is bound to the function definition; the gate reads it on every call.

### 2. Add a new policy rule (no Python required)

```yaml
# policy.yaml
account_sensitivity:
  "1030":
    reason: "Customer funds — regulatory segregation"
    tier_override: T2     # any tool touching this account is bumped to T2
tier_routes:
  T2:
    require_actor_kinds: [human]
    require_distinct_proposer_confirmer: true
    max_age_business_days: 5
```

Finance teams edit policy without touching code.

### 3. Add a new matcher or workflow step

```python
class MyMatcher(MatcherBase):
    tier = Tier.T1   # or T2 if confidence < threshold
    def match(self, gl, sl, *, ctx) -> MatchProposal | None: ...
```

Auto-discovered via entry points. Inherits the gate, audit, and identity
primitives without reimplementing them.

## What we explicitly do NOT automate

- Any T3 action — ever.
- Any decision in a closed period without reopening (which itself needs T3
  dual approval).
- Any policy edit (the policy file is itself a controlled artifact; PRs to
  it are tracked).
- Any tool whose tier is unset (defaults to T2 — fail safe).
- Dropping audit records (forbidden by SQLite `BEFORE DELETE` trigger).

## What this looks like to a controller

> Your AI agent is allowed to suggest matches all day long without asking
> you. It can also lock in the obvious ones — exact-amount matches under
> your materiality threshold — and you'll see them in your audit log when
> you want to look. The moment a match is fuzzy, large, or touches a
> sensitive account like customer funds, the agent has to wait for you to
> click Approve. And for anything that moves real money out of the
> company — paying a vendor, submitting an ACH file — *two* people have
> to click Approve, neither of which can be the agent. That's the gate.

See also:

- [The policy gate](the-policy-gate.md) — the chokepoint itself
- [State machines](state-machines.md) — what happens under concurrency
- [Where data comes from](where-data-comes-from.md) — the ingestion side
