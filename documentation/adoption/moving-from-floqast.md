---
title: Moving from FloQast to closegate
description: The honest comparison and co-existence pattern for finance teams on FloQast considering closegate — open-source policy gate, MCP-native surface, and verbatim audit trail.
---

# Adoption — moving from FloQast

<div class="answer-box" markdown>
**You are on FloQast today (or evaluating between FloQast and closegate).** This page is the honest comparison plus the co-existence pattern. FloQast keeps close task management, high-volume auto-rec, and tight Excel integration; closegate adds an open-source policy gate, verbatim auditable controls, and an MCP-native surface that composes with the AI tools your team already uses without going through FloQast's Agent Builder.
</div>

You're on FloQast today (or evaluating between FloQast and closegate).
This page is the honest comparison + the co-existence pattern.

Many of the
[moving from BlackLine](moving-from-blackline.md) points apply — the
two vendors solve overlapping problems. The differences below are
specific to FloQast.

## Why teams consider closegate alongside FloQast

- FloQast's "Agent Builder" lets you compose AI workflows but the
  underlying policy gate is closed-source. You can build agents;
  you can't audit the gate they run through.
- FloQast's audit trail is solid but it lives inside FloQast — your
  auditor sees what FloQast surfaces, not the verbatim policy clause.
- closegate's MCP-native surface composes with the AI tools your
  team already uses (Claude Desktop, Cursor) without going through
  Agent Builder.

## What FloQast does well

- **Close task management.** FloQast's roots are in close
  collaboration; the per-task workflow, sign-offs, and team status
  views are mature.
- **Auto-rec for high-volume accounts.** FloQast Match is fast and
  scales to high transaction volumes.
- **Tight Excel integration.** Many teams live in Excel; FloQast's
  Excel add-in is the right answer for those teams.
- **Mid-market install base.** Strong product-market fit for the
  100–1,500 employee finance teams.

## What closegate does that FloQast doesn't

- **Verbatim policy clause on every refusal.** When the gate
  refuses, the operator sees the exact clause from `policy.yaml`
  (and quotes it back to anyone asking). FloQast records "Match
  blocked"; closegate records "Match blocked because: <verbatim
  rule text>".
- **MCP-native composability.** Plug closegate into any MCP client;
  no need to build inside FloQast Agent Builder.
- **Per-AI-session audit attribution.** Every audit row tags the
  LLM model + session id, so you can answer "which agent made this
  decision" at the per-session granularity. FloQast aggregates at
  the agent-name level.
- **Open-source standalone primitive.** Use `closegate_policy`
  beyond the close — treasury approvals, AR write-offs, vendor
  master changes.

## The co-existence pattern

```
   ┌──────────────────────────────────────────────────────┐
   │  FloQast (close workflow + task mgmt + Auto-rec)     │
   │                                                       │
   │   ┌────────────────────────────────────────────┐     │
   │   │  closegate (policy gate for AI-mediated     │     │
   │   │   matching + exception triage + escalation) │     │
   │   └────────────────────────────────────────────┘     │
   └──────────────────────────────────────────────────────┘
```

Same pattern as the BlackLine co-existence. FloQast for the
workflow + the matcher; closegate for the AI-decision surface.

## Specific FloQast integrations

### Auto-rec output → closegate (review queue)

- FloQast Auto-rec produces matches; export the proposed matches
  via CSV; pipe through closegate's
  [CSV adapter](../integrations/csv-and-batch.md).
- AI agents in closegate can then propose / review / escalate
  matches that FloQast's deterministic matcher couldn't auto-rec.
- The combined audit trail shows: FloQast matched these N items;
  closegate's policy gate processed these M AI-mediated items;
  here are the decisions with verbatim clauses.

### FloQast tasks → closegate envelopes

- Map FloQast close-tasks to closegate approval envelopes for any
  task that benefits from SoD + verbatim-clause refusal.
- The task stays in FloQast (so the team sees one task list); the
  approval lives in closegate.

## When to fully migrate off FloQast

FloQast's task-management story is sticky. Teams that fully migrate
typically:

- Are mid-market engineering-led with strong internal infra
- Want everything in one open-source stack
- Are willing to build their own task-management on top of the
  audit log

For most teams the co-existence pattern is the better answer.

## Pitfalls

- **Don't try to recreate FloQast Match in closegate.** closegate's
  matcher is conservative by design and tuned for AI-mediated
  review of the long tail. FloQast Match is optimised for
  high-volume auto-matching at scale. They're different tools for
  different cuts of the work.
- **Don't double-audit.** Same advice as the BlackLine page —
  decide whose audit log is the source of truth on the AI-decision
  surface.
- **Don't migrate your existing teams to a new UI mid-quarter.**
  Pick the closegate workspace as primary at a quarter boundary or
  after the year-end close — never mid-close.

## See also

- [Moving from BlackLine](moving-from-blackline.md)
- [Moving from spreadsheets](moving-from-spreadsheets.md)
- [Change management](change-management.md)
- [30/60/90 pilot plan](30-60-90-pilot-plan.md)
