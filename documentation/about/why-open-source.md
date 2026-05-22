---
title: Why closegate is open source — the policy-gate transparency argument
description: The honest answer to "why isn't closegate a SaaS product?" — the policy-gate transparency case, what the moat actually is, and who closegate is for.
---

# Why open source

<div class="answer-box" markdown>
**This page is the honest answer to "why isn't closegate a SaaS
product?"** Because the policy gate is a compliance moat — but only if
your auditor cannot see inside it. Every funded AI-finance vendor keeps
their gate closed-source; closegate exists so finance teams can have
the gate as a reviewable artifact, inspectable by their own engineering
team, their external auditor, and their own due-diligence process.
</div>

## The short answer

Because the **policy gate** is a compliance moat — but only if your
auditor cannot see inside it.

Every funded vendor in the AI-finance space (BlackLine, FloQast,
Numeric, Ramp, Brex, Vic.ai, AppZen, Tabs, Tesorio, Trullion) has
shipped an "agentic" product in 2025–2026, and every one of them keeps
their gate closed-source. The pitch to enterprise buyers is "we have
solved the AI-control problem." The reality is that the buyer is
required to trust the vendor's word, since the gate's source is not
inspectable.

For a startup or mid-market company evaluating these vendors, two
problems follow:

1. **Buyer due diligence is hard.** Your CISO and your external auditor
   have to take the vendor's controls on faith. The SOC 2 report
   describes the controls in English; it doesn't show the
   `policy.gate(action, match, actor, accounts, rationale)` function.
2. **Lock-in is structural.** Once your team has built a process on top
   of vendor X's gate, swapping to vendor Y is a 6-month migration of
   policy + identity + audit-log semantics.

closegate exists so finance teams can have the gate as **a reviewable
artifact** — auditable by their own engineering team, by their external
auditor, and by their own due-diligence process.

## What closegate is *not* trying to do

It is not trying to replace BlackLine or Numeric. Those companies have
sales teams, customer success, hosted infrastructure, and 24/7 support
— things an open-source framework cannot match.

It is trying to be the **reference architecture** that:

- Lets a finance team's engineering arm build internal automation
  faster (you don't reinvent the gate).
- Gives a finance team's audit team a thing to point at when they
  evaluate a commercial vendor (you can ask the vendor how their
  approach differs from closegate's, and judge the answer).
- Becomes the de facto OSS substrate that other tools compose on top of
  (MCP-native; works with any LLM provider via the Claude Agent SDK or
  similar abstractions).

## Why we believe the moat doesn't disappear by being open

A vendor's compliance moat is **not the source code of the gate**. The
moat is the *combination* of:

- A gate that does the right things (commodity, once written)
- A SOC 2 Type 2 attestation over the deployment running it
- A hosted infrastructure with high availability
- 24/7 customer support
- A sales motion that gets a deal through procurement
- An integration network that ships connectors before customers ask
- A brand that procurement teams recognize

closegate gives away the gate (the cheapest part). What remains is what
finance teams should pay for if they want commercial — and what
companies that **don't want to pay** can self-host.

## Who closegate is for

| Profile | Fit |
|---|---|
| Series A SaaS, 1-3 engineers, controller wants automation | **Excellent.** Self-host; pilot in 4 weeks. |
| Series B/C with internal engineering | **Excellent.** Build your own workflows on top; keep IP. |
| Public mid-cap with strong compliance team | **Good.** Use as a reviewable reference even if you also run commercial. |
| 100K-employee Fortune 500 | **Probably not.** Commercial vendors will fit better; closegate is a reference for due diligence. |
| Pre-product startup | **Not yet.** Build your business first; close-week is not the bottleneck. |

## Why "policy chokepoint" is the right framing

We could have positioned closegate as "an AI accounting tool" or "an
LLM reconciliation library." We didn't, because:

1. Calling it "an AI tool" suggests the LLM is the value. It isn't —
   the gate around the LLM is the value. The LLM is a swappable
   component.
2. Calling it "a reconciliation library" suggests reconciliation is the
   point. It isn't — reconciliation is the M0 demo. The architecture
   generalizes to AP 3-way match, AR cash application, vendor
   onboarding, SOX controls testing, and anything else where an AI
   agent needs to take gated actions on a finance system.

"The policy chokepoint for finance AI agents" frames closegate as
**infrastructure** — the thing other tools build on top of.

## Why now

Three timing arguments converge:

1. **Regulatory pressure.** PCAOB's 2024 GenAI Spotlight + the 2025
   follow-ups + CSA's NIST AI RMF Agentic Profile (Dec 2025) have
   created a clear "what auditors expect" benchmark for AI in
   finance. The benchmark is reproducible in code; closegate codifies
   it.
2. **Vendor race.** Every funded competitor is racing to ship agentic
   products. Their gates are being built right now, behind closed
   doors. An OSS reference architecture that lands before the market
   consolidates has structural value.
3. **MCP standardization.** The Model Context Protocol gives a stable
   tool-invocation surface that an OSS framework can target without
   betting on any one LLM provider. closegate's MCP server runs
   identically inside Claude Desktop, Cursor, the OpenAI Apps SDK,
   and Mastra.

## Where the project goes from here

The [roadmap](roadmap.md) is candid: M0 is the foundation refactor, M1
is documentation, M2 is UX, M3 is a second reference workflow (AP
3-way match), M4 is distribution channels, M5 is community + i18n.

closegate is **pre-1.0** through all of M0..M4. A 1.0 release will
include:

- A formally constituted maintainer organization
- A published deprecation policy + LTS branch promise
- A SOC 2 readiness mapping reviewed by a third-party auditor
- A community RFC process

Until then, the project is solo-maintained and accepts small fixes +
issues; large drive-by PRs without prior issue discussion are
declined.

## How to support closegate (if you want to)

- **Use it.** Pilot it, file issues, share what worked and what didn't.
- **Sponsor it.** GitHub Sponsors / Open Collective coming with v1.0.
- **Hire from it.** If you're hiring finance-engineering folks,
  contributors are signal.
- **Don't fork it silently.** If your company builds something
  proprietary on top, that's fine — but PRs upstream of generally
  useful improvements keep the framework healthy.

## Where to go next

- [Roadmap](roadmap.md) — what's shipping next
- [What is closegate?](../for-finance-teams/what-is-closegate.md) — the team-facing version of this page
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — for engineers evaluating the framework
