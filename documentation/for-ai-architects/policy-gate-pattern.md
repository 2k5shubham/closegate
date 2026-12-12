---
title: The policy gate pattern for LLM tool use
description: Design principles behind closegate's policy gate — the single chokepoint every state-changing tool call passes through, with SoD, materiality, and tier-routing enforced server-side.
---

# The policy gate pattern

<div class="answer-box" markdown>
A policy gate is a server-side function that decides, for every tool call,
whether the call is allowed *given the current state of the world*. The gate
runs in the LLM's tool-call critical path; the LLM cannot bypass it. closegate
ships a reference implementation, but the pattern generalizes to any
agentic system where actions have consequences (finance, ops, security).
</div>

## The shape of a gate decision

Every gate decision answers four questions:

1. **Who is acting?** An LLM actor (`llm:agent-001`), a human actor
   (`human:alice`), or the engine itself (`engine:v1`). Identity comes from
   the MCP client; tampering = the call is rejected.
2. **What are they trying to do?** A specific tool call on a specific
   subject (e.g. `confirm_match` on `match-id=42`).
3. **What's the current state of the subject?** Read from the database
   under the same transaction the gate will write to.
4. **Does the policy permit this transition?** Encoded as rules in
   `policy.yaml` plus tier-routing in the tool's `@register_tool` decoration.

The gate returns `Allow` or `Deny(reason, rule_id, source_pointer)`. There
is no "ask the human" branch — that's what HITL approval envelopes are for,
and they're modeled as a separate FSM state (`AWAITING_APPROVAL`), not as
a gate intermediate.

## Tier-routing is the design

closegate's tier model is the spine of the gate:

| Tier | Reversibility | Routing |
|---|---|---|
| **T0** | Read-only | Auto. Anyone, no audit beyond standard request log. |
| **T1** | Reversible | Auto. Audit-logged. Engine can do this. |
| **T2** | Reversible + above-materiality | Requires a *distinct human actor* from the one that proposed. SoD enforced server-side. |
| **T3** | Irreversible (e.g. payment submission) | Requires **two distinct human actors** — preparer ≠ approver ≠ payer. Classic SoD triangle. |

The annotation lives on the tool, not on the rule. That means tier
assignment is *part of the API contract*, visible in `mcp/server.json` so
clients (Claude Desktop, LangGraph, Mastra) can route UI-side accordingly.

```python
from closegate_policy.tiers import Tier, register_tool

@register_tool(tier=Tier.T2, idempotency_scope="match_id")
def confirm_match(match_id: str, actor_id: str, rationale: str) -> Match:
    """Confirm a proposed match. SoD + materiality enforced by the gate."""
    ...
```

Read more: [what we automate](../concepts/what-we-automate.md).

## What makes a good gate

closegate's design choices, distilled:

1. **The gate runs in the writer transaction.** Read-then-decide-then-write
   are one atomic unit. No TOCTOU window.
2. **Rules cite their source.** Every refusal returns a JSON-pointer into
   `policy.yaml` — auditors don't have to take our word for it. See
   [reasoning replay](../concepts/reasoning-replay.md).
3. **State machines, not booleans.** Every gated subject has an explicit
   [FSM](../concepts/state-machines.md) (match, approval, workflow run, agent
   session, ingestion job, exception, period close). Gates check FSM
   transitions, not ad-hoc state flags.
4. **Defaults refuse.** Tools that aren't `@register_tool`-decorated can't
   even be exposed — the MCP server filters them out at startup.
5. **Idempotency is part of the contract.** Each tool declares an
   `idempotency_scope`; the gate dedups replays under that scope. No "did
   the LLM accidentally pay this invoice twice" failure mode.

## Where the gate ends

The gate decides *whether* a tool call may proceed. It doesn't:

- **Generate prompts.** That's the agent layer.
- **Choose which tool to call.** That's the LLM.
- **Render UI.** That's the workspace (or Slack, Teams, your inbox).
- **Send the email / Slack message.** That's the [outbox worker](../concepts/audit-trail.md) —
  side effects fire after the gate transaction commits.

This division of labor is what makes the pattern auditable. The gate is a
small, testable function. The agent is a separate process. The UI is a
separate codebase. Each can be evaluated and replaced independently.

## How to extend the gate

You'll typically extend in two ways:

- **Add a new rule to `policy.yaml`.** Materiality threshold by entity,
  sensitive-account allowlist, tier override for a specific account. The
  rule is YAML; the gate reads it at startup and lints it.
- **Add a new tool.** `@register_tool(tier=...)` + implement the function +
  document it in `server.json`. The gate picks up the new tool automatically;
  the `eval/dimensions/policy_enforcement.py` suite exercises the gate
  against the new tool's tier on every CI run.

For deep customization (a new tier, a new gate predicate), look at
[`closegate_policy/gate.py`](https://github.com/esploro-group/closegate/blob/main/packages/closegate_policy/src/closegate_policy/gate.py).
It's ~600 lines of explicit Python — readable end-to-end in 30 minutes.

## Anti-patterns to avoid

- **Gating in the agent.** "I'll prompt the LLM not to call this tool above
  $10K." → the LLM can ignore the prompt. The gate is the only enforcement
  surface that holds under adversarial prompts. See [prompt injection
  risks](../questions/prompt-injection-risks-in-finance-ai-agents.md).
- **Gating only at the UI.** Slack / Teams approval flows are great for
  user experience, but the gate must *also* enforce SoD server-side. UI is
  defence-in-depth, not the only line.
- **Letting the LLM choose its actor identity.** Actor identity is set by
  the MCP client at connection time, not in tool arguments. A tool that
  takes `actor_id` as a parameter is bypassing the boundary.

## Related

- [Segregation of duties](../concepts/segregation-of-duties.md)
- [Materiality](../concepts/materiality.md)
- [State machines](../concepts/state-machines.md)
- [Threat model summary](threat-model-summary.md)
- Upstream: [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)
