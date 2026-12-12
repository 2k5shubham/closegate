---
title: closegate launch announcement templates — HN, LinkedIn, X, Mastra
description: Ready-to-adapt closegate launch templates for Show HN, LinkedIn, finance-Twitter, and Mastra / LangGraph template galleries, plus sequencing guidance.
---

# Launch announcement templates

<div class="answer-box" markdown>
**Templates for the maintainer (or any community member) to adapt for
closegate's public launch.** Nothing posts automatically — each channel
needs a human author who owns the relationship with that audience. The
page covers Show HN, LinkedIn, finance-Twitter, and the Mastra /
LangGraph template-gallery submissions, plus the weekday sequencing
that gives each audience a clean landing window.
</div>

Templates the maintainer (or any community member) can adapt for
the public launch of closegate. **Nothing posts automatically** —
each channel needs a human author who owns the relationship with
that audience.

Use these as the starting draft. Cut, polish, sit with for an
hour, then post. Don't post all four in the same day — spread
across a week so each lands cleanly in its own audience.

## Sequencing

| Day | Channel | Goal |
|---|---|---|
| **Tuesday morning ET** | Show HN | Reach the technical audience first; HN traffic stays alive ~24 hours |
| **Tuesday afternoon ET** | LinkedIn | Reach the finance / CFO audience in their work window |
| **Wednesday morning ET** | Finance-Twitter / X | Reach the controller / FP&A community |
| **Within the week** | Mastra template gallery + LangGraph templates | Reach the agent-builder developer audience |

Why Tuesday: HN's algorithm favours Tue-Thu mornings (UTC-5/UTC-8
US peak); avoid Monday (people are catching up) and Friday (people
have checked out).

## Show HN template

> **Title** (80-char max): Show HN: closegate — open-source policy chokepoint for finance AI agents

**Body**:

> Hi HN — I built closegate, an open-source policy gate + audit log
> for putting AI agents in front of finance reconciliation and AP
> 3-way match workflows.
>
> The problem: every funded finance vendor in 2025-26 (BlackLine,
> FloQast, Numeric, Ramp, Brex, Vic.ai, AppZen) has shipped
> "agentic" products. Each one solves the audit-trail / SoD /
> materiality / HITL problem with a **policy gate** — a single
> chokepoint that AI tool calls pass through. Every one of them
> keeps that gate closed-source because it's their compliance moat.
>
> There was no credible open-source reference for that gate. So I
> wrote one.
>
> closegate is:
> - A pip-installable policy gate (`closegate_policy`) — Python
>   Protocol + `policy.yaml`; outputs Allow / RequireHumanApproval
>   / Deny per tool call
> - MCP-native — plugs into Claude Desktop, Cursor, OpenAI Apps
>   SDK, Mastra, your custom client
> - Append-only audit log (SQLite triggers + hash chain;
>   tamper-evident; `audit verify` actively checks)
> - Two reference workflows: reconciliation (8 tools) + AP 3-way
>   match (8 tools); each tier-annotated per NIST AI RMF Agentic
>   Profile (T0/T1/T2/T3)
> - Ingestion adapter scaffolds for the highest-volume US finance
>   sources: Stripe, Plaid, Mercury, QuickBooks, NetSuite
> - Slack + Teams notifier scaffolds with deeplink-only chat-side
>   surface (chat tokens never sign audit records)
> - 659+ tests; Vue web workspace with batch approval + glass-box
>   audit replay + multi-tz close-overlap detection
>
> Repo: <https://github.com/esploro-group/closegate>
> Docs: <https://docs.esploro.group/closegate/>
> Quickstart: `uvx closegate-engine init my-deployment --workflow=both`
>
> The framework is Apache-2.0. The compliance moat doesn't belong to
> any vendor — it belongs to you.
>
> Happy to answer questions about the policy-gate pattern, the
> audit-log design choices (why SQLite triggers vs. hash-chain-only),
> the NIST AI RMF tier model, or the integration scaffolds.

**Why this works**:

- Opens with the problem; HN respects problem statements over
  product copy.
- Names the comparable closed-source vendors. HN respects honesty
  about competition.
- Specific technical detail (tier-annotated tools; SQLite triggers;
  hash chain). HN doesn't reward vagueness.
- Invites questions on specific framing. HN comments are 80% of
  the value; signal what you want to discuss.

## LinkedIn template

> **Audience**: CFOs, controllers, finance ops, audit partners.
> Tone: confident but not promotional. No hashtag spam.

> closegate is now open source.
>
> Every finance vendor shipping "agentic" products in 2025-26 —
> BlackLine, FloQast, Numeric, Ramp, Brex, Vic.ai — keeps their
> AI-decision **policy gate** closed source. It's their compliance
> moat.
>
> closegate is that gate, open-sourced.
>
> What that means for a finance team putting AI tools (Claude,
> Cursor, custom GPT) near the GL:
>
> ✓ Every AI-mediated decision is audit-logged with the verbatim
>   policy clause
> ✓ Segregation of duties is enforced structurally — a compromised
>   actor can't approve their own match
> ✓ Materiality, sensitive accounts, dual-HITL on payment runs all
>   policy-driven (no code changes)
> ✓ MCP-native — works with whatever LLM your team prefers
> ✓ Apache-2.0; runs on your own infrastructure
>
> The reference workflows: reconciliation + AP 3-way match
> (`requestor ≠ approver ≠ payer`).
>
> Docs: docs.esploro.group/closegate/ — includes the auditor walkthrough, the
> ROI calculator, the 30/60/90 pilot plan, and a candid "moving
> from BlackLine / FloQast / spreadsheets" guide.
>
> Built for finance teams who want AI leverage without losing the
> controls SOX + their external auditor require.
>
> Comments + DMs open. What's the worst thing your team is doing
> with AI today that closegate could gate? I'd like to hear.

## Finance-Twitter / X template

> **Audience**: controllers, FP&A leads, finance-ops folks. Tone:
> punchy + technical. Thread format works better than single tweet
> for this content.

**Tweet 1** (the hook):

> Every funded finance vendor shipped an "AI agent" in 2025-26.
>
> Every one of them keeps the audit-trail + SoD layer closed source.
> That layer is their entire moat.
>
> So I built closegate, an open-source policy gate for finance AI
> agents.
>
> 🧵

**Tweet 2** (the what):

> closegate is the chokepoint every AI tool call passes through.
>
> Per-call: Allow / RequireHumanApproval / Deny — based on
> materiality, SoD, sensitive accounts, and verbatim rules from your
> `policy.yaml`.
>
> Every decision: actor + rationale + policy clause, audit-logged.

**Tweet 3** (the proof):

> Reference workflows:
>
> 1. Reconciliation (the long tail of GL/SL diffs)
> 2. AP 3-way match (requestor ≠ approver ≠ payer enforced
>    structurally)
>
> Ingestion: Stripe, Plaid, Mercury, QuickBooks, NetSuite scaffolds.
> Notifiers: Slack + Teams with chat-side-deeplinks (never approvals).

**Tweet 4** (the call):

> Try it: `uvx closegate-engine init my-deployment --workflow=both`
>
> Docs (with auditor walkthrough + ROI calculator):
> docs.esploro.group/closegate/
>
> Repo: github.com/esploro-group/closegate
>
> Apache-2.0. Built for the finance teams already putting Claude
> near their GL.

## Mastra template gallery submission

Mastra accepts template submissions via PR to
<https://github.com/mastra-ai/mastra/tree/main/templates>. The
template should be a working Mastra agent that wraps the closegate
MCP server.

**Template name**: `closegate-finance-policy-gate`

**Template README**:

> A Mastra agent template that uses the closegate MCP server to
> gate every finance-related tool call. Plug-and-play for teams
> building finance AI agents on Mastra.
>
> ```ts
> import { Agent } from "@mastra/core";
> import { MCPClient } from "@mastra/mcp";
>
> const closegate = new MCPClient({
>   command: "uvx",
>   args: ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
>   env: { CLOSEGATE_ACTOR_ID: "llm:my-agent-v1" },
> });
>
> export const financeAgent = new Agent({
>   name: "finance-controller",
>   instructions: `You are a finance controller. ...`,
>   tools: await closegate.listTools(),
> });
> ```
>
> Every tool call routes through closegate's policy gate. Above-
> materiality matches are refused with verbatim rule text the
> agent quotes back to its user.

## LangGraph template submission

Similar shape for the LangGraph community templates at
<https://github.com/langchain-ai/langgraph/tree/main/examples>.
Submit a notebook that wires closegate's MCP server as a tool
node in a LangGraph state machine.

## What not to do

- **Don't post all four channels the same day.** Audiences cross-
  pollinate; an HN post that hits Reddit's r/programming the next
  day reads as organic; the same content auto-syndicated reads as
  marketing.
- **Don't use stock screenshots.** Use a real workspace snapshot
  with real (synthetic) data. The synthetic seed packs were
  built for this.
- **Don't bury the open-source license.** Apache-2.0 is the
  framing that wins audience trust; lead with it.
- **Don't pretend you have a team.** If you're solo-maintained
  today, say so. The community responds to candor.

## After posting

- Reply to every comment on HN within 6 hours of posting; the HN
  algorithm rewards engagement.
- DM-respond to LinkedIn questions. The CFO audience responds to
  1:1 outreach more than to public threads.
- Track inbound: GitHub stars, PyPI downloads, docs site
  analytics. Bookmark which audience drives which kind of inbound.

## See also

- [MCP registry submission](mcp-registry-submission.md) — submit
  the manifests *before* the launch announcements
- [3-minute demo script](demo-script.md) — record the video
  *before* the launch announcements; embed in HN + LinkedIn
- [Video tutorial library](../tutorials/video-library.md) — record
  these *after* the launch for the next wave of inbound
- [Roadmap](roadmap.md) — M4.8 lives here
