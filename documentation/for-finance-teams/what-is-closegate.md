---
title: What is closegate — a plain-English explainer for finance teams
description: closegate is open-source software that lets finance teams put AI agents in front of close, reconciliation, and AP three-way match without losing the controls SOX and auditors require.
---

# What is closegate?

<div class="answer-box" markdown>
**closegate is open-source software** that lets your finance team put an AI
agent in front of reconciliation, close, and AP three-way match — without
giving up the controls that SOX, your external auditor, and your own
conscience require. It is the **policy gate**: the single chokepoint every
state-changing tool call passes through. Everything else — the matcher,
the audit log, the approval inbox, the AI agents — composes around it.
</div>

## The 60-second pitch

Your team spends close-week chasing the long tail of GL/SL differences:
$0.18 bank fees, batch settlements that match three subledger lines to
one GL line, the occasional vendor that posted under the wrong
reference. Software has been bad at this for thirty years because the
rules are partly deterministic and partly judgment.

LLMs are good at the judgment part. But you cannot put a generic LLM
near your general ledger — it will confidently hallucinate matches,
ignore materiality, and leave no audit trail. Every commercial vendor
in the space (BlackLine, FloQast, Numeric, Ramp, Brex, Vic.ai) has
solved this with a **policy gate**: a single chokepoint every
state-changing tool call passes through, that enforces SoD,
materiality, HITL, and a tamper-evident audit log. They keep their
gate closed-source — it's their compliance moat.

closegate is that gate, open-sourced. You get the moat. Your team
gets to build their own AI workflows on top of it. Your auditor gets
a system that records the verbatim policy rule on every blocked
decision.

## What changes for your team

| Today | With closegate |
|---|---|
| Analyst opens five browser tabs, exports to Excel, eyeballs the long tail | Agent surfaces the long tail in an inbox, with a side-by-side diff and the agent's reasoning |
| "I think this $0.18 is a bank fee" written in a journal-entry note | "I think this $0.18 is a bank fee — see SL-2026-04-0042 settled 6 hours later" attached to the audit row |
| Above-materiality matches require an analyst to remember to ask the controller | Above-materiality matches **cannot be confirmed** without a different human actor — the system refuses |
| External auditors ask "how did you decide to confirm this?" two weeks after close | Verbatim policy rule + actor + reasoning are one query away |
| Reopening a closed period is a Slack DM to "the right person" | Reopening requires two distinct human actors; both are recorded |
| Duplicate-billing fraud catches happen by accident months later | The anomaly panel surfaces duplicate references the moment they enter the ledger |

## How it works in one paragraph

You connect closegate to your existing GL (NetSuite / QuickBooks /
Xero / Sage) and your subledger / bank feed (Stripe / Plaid /
Mercury / direct SFTP). The deterministic matcher pairs entries by
account + currency + amount + reference (with configurable
tolerances). Above-materiality matches and anything touching a
sensitive account route to a **human inbox**; sub-threshold exact
matches auto-confirm with an audit row. AI agents (Claude / Cursor /
Mastra / your custom) can propose matches and investigate exceptions
via the MCP tool surface, but the gate refuses anything they can't
back up — and every refusal is logged with the verbatim policy clause
the operator quotes back when asked.

## The four pieces

1. **The policy gate** — `closegate_policy` package, pip-installable
   standalone. Reads `policy.yaml`; produces one of three answers per
   tool call: `Allow` / `RequireHumanApproval` / `Deny`.
2. **The reconciliation engine** — runs the matcher, persists matches,
   exposes the workflow via MCP tools + resources.
3. **The agent harness** — FastAPI service that hosts AI-agent chat
   sessions and brokers MCP tool calls under each session's actor
   identity.
4. **The workspace** — Vue web UI for your controller: KPI dashboard,
   approval inbox, batch operations, side-by-side diff, glass-box
   audit replay.

## What closegate is not

It is **not an ERP.** It does not own your general ledger of record.
It does not ingest data on its own — you connect it to your existing
systems via the
[ingestion adapter contract](../concepts/where-data-comes-from.md).

It is **not a SaaS product.** You install it in your own
infrastructure. The maintainers do not see your data, and there is no
closegate.com to compromise.

It is **not a substitute for your audit.** It is the substrate that
makes the audit conversation easier.

It is **not a replacement for your finance team.** It is leverage for
your finance team. The
[automation comfort ladder](../adoption/automation-comfort-ladder.md)
walks through how to dial automation up at the pace your team is
comfortable with.

## Why open source

Three reasons:

1. **No vendor lock-in.** Your audit team can see the gate logic; your
   security team can audit the threat model; your engineering team
   can fork the framework. The compliance moat doesn't belong to any
   vendor — it belongs to you.
2. **MCP-native, model-agnostic.** Works with Claude Desktop, Cursor,
   Mastra, OpenAI Apps SDK. If you change LLM provider next year,
   the framework doesn't change.
3. **The community gets stronger together.** Vendor-specific
   integrations (Stripe adapter, NetSuite adapter, holdco starter
   policy) accumulate as community contributions rather than as
   per-vendor product lock-ins.

See [why open source](../about/why-open-source.md) for the deeper
read.

## When closegate is the right fit

✅ You're a US finance team (UK / EU / APAC are M5b on the
   [roadmap](../about/roadmap.md))
✅ You're under SOX / SOC 2 / audit pressure
✅ You're already using or planning to use AI tools (Claude / Cursor /
   custom GPT) somewhere in the finance stack
✅ You have at least 3 distinct human approvers available
✅ Your data passes the
   [data readiness checklist](../adoption/data-readiness-checklist.md)

❌ You're a 5-person company with no audit obligation — the
   framework's overhead exceeds its benefit at that scale
❌ You don't have AI tools in the picture and don't plan to — a
   policy gate without agents to gate is just an inbox
❌ Your data is fundamentally unreliable — closegate doesn't fix
   data; it gates AI working on top of data

## Where to go next

- [Day in the life](../case-studies/saas-startup-50-person.md) —
  narrative walkthrough at a typical SaaS company
- [Glossary](../glossary.md) — tech-to-finance vocabulary
- [The policy gate](../concepts/the-policy-gate.md) — the mental
  model
- [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md) — how
  to start
- [Data readiness checklist](../adoption/data-readiness-checklist.md) —
  10-min self-scoring before you commit
