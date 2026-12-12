---
title: closegate for CFOs — the pitch on a page
description: One-page CFO pitch for closegate. Your finance team will deploy AI agents in close within 18 months; closegate is the open-source alternative to six-figure BlackLine / FloQast contracts.
---

# closegate for CFOs

<div class="answer-box" markdown>
**Your finance team is going to put AI agents in their close process in the
next 18 months.** closegate makes that fast and auditable; the alternative
is buying it from BlackLine, Numeric, or FloQast at six-figure ACVs with
no source-code visibility. This page is the pitch your finance lead can
paste into an internal memo. The PDF version is tracked under
[PLACEHOLDERS.md](../assets/PLACEHOLDERS.md).
</div>

---

## The thesis in one sentence

> Your finance team is going to put AI agents in their close process in the
> next 18 months. closegate makes that fast and auditable; the
> alternative is buying it from BlackLine, Numeric, or FloQast at
> 6-figure ACVs with no source-code visibility.

## The pain you already know

Your team's senior controller spends a third of close-week eyeballing the
long tail: GL/SL pairs that match within $5 but not exactly; batch
settlements that match three subledger lines to one GL line; the
occasional vendor that posts to the wrong reference. This is judgment
work; software has been bad at it for 30 years.

LLMs are good at judgment work. But you cannot put a generic LLM near
your GL — it will confidently hallucinate, ignore materiality, and leave
no audit trail. Every funded vendor in the space (Numeric, FloQast,
BlackLine, Ramp, Brex, Vic.ai, AppZen, Tabs, Tesorio, Trullion) has
shipped "agentic" products in 2025–2026. Every one of them keeps the
**policy gate** — the chokepoint that enforces SoD, materiality, HITL,
and a tamper-evident audit log — closed-source. It is their compliance
moat.

## What closegate is

closegate is the gate, open-sourced. You install it in your own
infrastructure. Your team builds AI workflows on top of it. The agent
proposes; the gate enforces; your auditor reviews verbatim rule text on
every blocked decision.

## What changes for your team

| Today | With closegate |
|---|---|
| Senior controller spends 12+ hours in close-week eyeballing long-tail matches | Long tail surfaces in an approval inbox; controller reviews 20-50 envelopes in <2 hours |
| Above-materiality confirms rely on the analyst remembering to escalate | Cannot be confirmed without a different human actor; the system refuses |
| External auditors ask "how did you decide?" weeks after close | Verbatim policy rule + actor + reasoning are one query away |
| Reopening a closed period is a Slack DM to "the right person" | Two distinct humans must approve; both are recorded |
| Your AI risk register answer is "we don't use AI in close" | Your answer is the [SECURITY.md threat model](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) + your `policy.yaml` |

## The ROI you can defend

The honest numbers (no marketing inflation):

- **Hours saved per close.** Vendor benchmarks across published case
  studies range 20–60 hrs/month. For a 5-person finance team that
  closes monthly, plan on **20-30 hrs/month** in the first quarter and
  potentially **40-50 hrs/month** as the policy matures and the agent
  picks up your team's judgment.
- **Exception backlog reduction.** Aged exceptions (>5 business days)
  are the SOX exposure surface. closegate's exception lifecycle FSM
  auto-escalates aged items; vendor benchmarks show 60-80% backlog
  reduction in the first two quarters.
- **Audit-prep effort.** External auditors ask the same 20 questions
  every year. closegate's audit log answers most of them by query
  rather than by interview. Plan on 30-50% reduction in
  PBC-list-fulfillment effort.

### Cost of ownership (TCO)

| Line item | Closed-source vendor (typical Series-A SaaS) | closegate |
|---|---|---|
| License | $30k-$150k/year ACV | $0 (open-source) |
| Engineering hours | Vendor handles | ~40-80 hours initial (pilot wiring + policy review) + 5-10 hours/month thereafter |
| Hosting | Vendor's cloud | Your own infra (single VM + SQLite is sufficient for sub-million-row deployments) |
| Model API cost | Vendor's contract terms | Anthropic at list rate; budget $200-$2000/month depending on close volume |
| Auditor uplift | Vendor provides report | Reuse the [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) text verbatim during your audit; auditor hours don't change materially |
| Lock-in risk | High — vendor-specific data model | None — open-source, your data lives in your SQLite |

A finance team that already has a strong engineering culture saves money
with closegate. A finance team without it should plan on a commercial
vendor or hire a fractional engineer for the first 90 days.

## The risk you must address

You **will** be asked by your audit committee: "What controls do we have
on the AI's behavior?" The answer cannot be "we trust the model."

closegate's answer is the **policy gate**. The model has *no* mutation
API except through the gate; the gate enforces SoD, materiality, and
sensitive-account rules server-side regardless of what the model says.
This is the same architecture every funded competitor builds — you just
don't have to rebuild it.

## The decision you're being asked to make

Pick one of three paths:

1. **Buy commercial.** Numeric / Vic.ai / BlackLine / FloQast. Fast,
   bounded effort, six-figure annual cost, vendor lock-in.
2. **Build internal from scratch.** 2-3 engineers for 6 months. You
   keep IP, but you also rebuild the policy gate. Most companies
   underestimate the audit/SOX work.
3. **Adopt closegate.** Hybrid. Use the open-source policy gate and
   reference workflows; your engineering effort goes into your
   `policy.yaml` and your custom matchers, not into the controls layer.
   Lower TCO than (1); faster than (2); preserves optionality to swap
   in commercial later.

Path 3 is the recommendation closegate exists to make defensible.

## What to do this week

1. Have your senior controller and your CIO read the
   [What is closegate?](../for-finance-teams/what-is-closegate.md) page
   and the [auditor one-pager](../for-auditors/one-pager.md).
2. Schedule a 30-min call with your external auditor; preview the
   [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
   control mapping.
3. Run `make demo` against the synthetic saas pack so you can see the
   gate fire in real time. (30 minutes; no real data involved.)
4. Read the [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md)
   and decide whether you have an internal champion ready to drive it.

If you reach this point and the answer is yes, the rest is execution.

## Where to go next

- [ROI calculator](roi-calculator.md) — interactive widget for your specific team size + close cadence
- [Risk register impact](risk-register-impact.md) — how closegate changes the AI-risk conversation
- [Total cost of ownership](total-cost-of-ownership.md) — honest deep-dive vs commercial vendors
- [Self-hosted alternative to BlackLine / FloQast](../questions/self-hosted-alternative-to-blackline-floqast.md) — head-to-head with the commercial vendors
