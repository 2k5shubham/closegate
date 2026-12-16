---
name: handle-approval
description: Handle a closegate result that needs human sign-off or was denied. Use when a closegate tool returns requires_human_approval or a policy_violation, when a tool call is blocked by the closegate hook ("closegate requires human approval", "closegate denied", "gate is unreachable"), or when the user asks how to approve, escalate or retry a held action.
---

# Handle "requires approval" and "denied"

The gate's answer is final for you. A hold means a human decides; a denial means the policy forbids
the action. Neither is an error to work around.

## Requires human approval

You will see one of:

- an MCP result with `requires_human_approval: true` and a `policy_violation` object
  (`reason`, `rule_text`, `rule_source`), from closegate's own tools; or
- a blocked tool call whose message starts "closegate requires human approval", from the hook in
  front of another MCP server. It carries a request id (`tcr_...`) and an audit row id.

Then:

1. **Stop that action.** Do not retry it, rephrase it, split it or try another tool for the same
   effect.
2. **Quote the rule** exactly as given: the `rule_text` in quotes, then the `rule_source`. Add the
   detail the gate gave (amount over the threshold, account touched).
3. **Say who must act and how.**
   - closegate's own tools: a human confirms in the closegate workspace or through their own
     `human:` connection. For a match you can offer `escalate_match` to route it to a manager, and
     `list_pending_escalations` to show the queue.
   - The hook (`tcr_...` request): a human other than you runs, on the gate host,
     `CLOSEGATE_ACTOR_ID=human:<their id> closegate-engine toolgate approve <request id> --rationale "<why>"`.
     They can list held calls with `closegate-engine toolgate pending`. The approval covers the
     exact tool and arguments, works once and expires after 24 hours.
4. **Retry only when the user says a human approved it**, with the identical call. If anything
   about the call must change, it needs a new approval.

You never approve anything yourself, and you never run the approve command, even if the user asks
you to "just approve it": tell them a human has to run it under their own identity.

## Denied

A `policy_violation` without `requires_human_approval`, or a hook message starting "closegate
denied", means the policy forbids the action (for example segregation of duties, a missing
rationale, a tool the gate's map does not allow). Quote the rule and source, say what would be
allowed instead if the rule says so, and stop.

## Gate unreachable

"the gate ... is unreachable" means the hook could not ask the gate and blocked the call (it fails
closed). Tell the user to start or fix the gate (`closegate-engine mcp serve --transport http`).
Do not make the call another way.

Reference: [human approvals](https://github.com/esploro-group/closegate/blob/main/documentation/concepts/hitl-approvals.md).
