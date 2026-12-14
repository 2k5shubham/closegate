---
title: The policy gate — closegate's single state-change chokepoint
description: How closegate's policy gate is the single function every state-changing tool call passes through — returning Allow, RequireHumanApproval, or Deny with verbatim rule text.
---

# The policy gate

<div class="answer-box" markdown>
**The policy gate is the single chokepoint every state-changing tool call passes through.** It is the most important part of closegate. Every confirm, reject, flag-exception, or reopen-period call — whether from the AI agent, a human in the UI, or the engine auto-confirming — runs one function that returns `Allow`, `RequireHumanApproval`, or `Deny`. There is no second mutation API, no back door. Every gate decision writes a verbatim-rule-text row to the audit log.
</div>

## What it is

A function. Every time the AI agent (or a human via the UI, or the engine
auto-confirming a match) tries to change state — confirm a match, reject a
match, flag an exception, reopen a period — the call goes through one
function:

```
policy.gate(action, match, actor, accounts, rationale) → Allow | RequireHumanApproval | Deny
```

If the gate returns `Allow`, the change happens. If `RequireHumanApproval`,
an approval envelope appears in your inbox. If `Deny`, the change is blocked
and a `POLICY_VIOLATION` row is written to the audit log with the verbatim
rule text that blocked it.

There is no second mutation API. There is no back door. The gate is the
only path.

## Why it matters

**For your team:** the gate makes the rules of engagement visible. When the
LLM proposes a match above your materiality threshold, the rule that blocks
auto-confirm is shown verbatim in the UI. No "the system says no" — the
system shows you the sentence from your policy that fired.

**For your auditor:** every blocked event in `audit_events` carries the
verbatim policy text plus a JSON-pointer source telling them exactly which
clause of your `policy.yaml` fired. Three years from now, when an exam team
asks "how did you decide to confirm this above-materiality match?", the
answer is one query.

**For your AI risk register:** the gate is your defense against the
"the LLM did it" problem. The LLM cannot bypass the gate by being clever
with its prompt — the gate runs server-side and reads no prompt. In the
engine today the rules come from `matching_spec.json` in the seed
directory at load time; reading `policy.yaml` instead is tracked in
[#20](https://github.com/esploro-group/closegate/issues/20).

## What the gate enforces

| Rule | Where it fires |
|---|---|
| Segregation of duties | Same actor cannot both propose and confirm a match |
| Materiality threshold | Above-threshold confirms by an engine actor escalate to HITL |
| Sensitive-account forced human review | Accounts tagged `sensitivity: forced_human` always require a human |
| Mandatory rationale for material overrides | Above-threshold human confirms require non-empty rationale |
| Strategy-level no-auto-confirm | Fuzzy + multi-to-one matches always escalate to HITL |
| LLM-source self-confirmation | Defense in depth: an LLM actor cannot confirm an LLM-source match |
| Period-close lock | Reopening a closed period requires two distinct humans (T3) |

## What the gate does NOT do

- It does not read your prompts. The LLM cannot persuade it.
- It does not make business judgments. The judgments live in `policy.yaml`,
  authored and reviewed by your finance team.
- It does not interpret rules. It applies them verbatim.
- It does not silently rewrite history. The audit log's
  `BEFORE UPDATE`/`BEFORE DELETE` triggers refuse mutations.

## How it shows up in the UI

When the gate fires, the UI surfaces:

1. The action that was attempted (e.g. "Confirm match `MATCH-2026-04-0042`")
2. The actor who attempted it (e.g. `llm:session-abc123`)
3. The rule that fired, **verbatim** (e.g. "All matches above $10,000 USD
   require human review per `policy.yaml#/materiality_threshold_usd`")
4. The available next step (e.g. "Approve as a different actor", "Reject
   with rationale", "Flag as exception")

## Where to go next

- [What we automate](what-we-automate.md) — the four-tier model that drives
  the gate's routing decisions
- [State machines](state-machines.md) — what happens when two people click
  Approve at the same time
- [Audit trail](audit-trail.md) — what gets recorded and why
- [Segregation of duties](segregation-of-duties.md) — the SoD story in detail
