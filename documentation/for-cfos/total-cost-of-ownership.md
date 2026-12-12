---
title: closegate total cost of ownership vs BlackLine / FloQast / Numeric
description: Honest three-year TCO breakdown for closegate vs commercial reconciliation vendors — implementation, ops, audit overhead, and when each option fits.
---

# Total cost of ownership

<div class="answer-box" markdown>
**An honest deep-dive on what closegate actually costs to deploy and operate, compared
to the commercial alternatives.** Year-one totals run $32k-$67k vs $50k-$200k for
Numeric / FloQast / BlackLine; steady-state $18-50k/year vs $30k-$150k/year. The math
flips if you don't have an engineering function. This page is the line-item breakdown
your finance lead can take into a budget meeting — including the hidden costs.
</div>

## The honest cost stack

Three categories of cost; deployment-size affects the numbers but
not the structure.

### 1. Implementation (one-time)

| Item | Hours | Rate | Cost |
|---|---|---|---|
| Pilot wiring (CSV adapter + initial seed load) | 16 | $200 | $3,200 |
| Policy review with controller + audit | 16 | $300 (controller) | $4,800 |
| Identity provisioning (deactivate demo actors, wire IdP) | 8 | $200 | $1,600 |
| External auditor walkthrough prep | 8 | $300 (controller) | $2,400 |
| Initial 30-day shadow run setup + monitoring | 16 | $200 | $3,200 |
| **Total implementation** | **64** | — | **$15,200** |

For teams without internal engineering, plan on a $15-25k
implementation cost via a fractional engineer or a closegate-
adjacent consultancy (these don't yet exist; M5 community work).

### 2. Ongoing infrastructure (monthly)

| Item | Notes | Cost |
|---|---|---|
| Hosting (single VM + SQLite) | t3.small or equivalent | $20-$50 |
| Monitoring + alerting | Datadog free tier or self-hosted | $0-$100 |
| Anthropic API (LLM calls) | $500-$2,000 depending on close volume | $500-$2,000 |
| Backup storage (immutable cold storage) | 7-year retention; ~1GB / month for active deployment | $5-$25 |
| Engineering on-call | 5-10 hours/month at $200/hr | $1,000-$2,000 |
| **Monthly total** | — | **~$1,525 - $4,175** |

Annualized: **$18-50k** depending on scale.

### 3. Audit / compliance (annual)

| Item | Notes | Cost |
|---|---|---|
| External auditor uplift | Most auditors don't change fees materially in year 1 | $0-$5,000 |
| AI risk register entry maintenance | Quarterly refresh, ~4 hours per | $1,200 |
| SOC 2 / ISO 27001 *of your deployment* | Vanta / Drata / Secureframe; highly variable | $5,000-$25,000 |
| **Annual compliance overhead** | — | **~$6,200 - $31,200** |

Worth noting: SOC 2 cost above is for *your deployment* — closegate
itself is a library and isn't certified. The cost is the same as for
any other internal SaaS-style deployment.

## Comparison: closegate vs commercial vendors

A typical Series A B2B SaaS evaluating reconciliation tooling sees:

| | closegate (self-hosted) | Numeric / FloQast / BlackLine |
|---|---|---|
| **License** | $0 | $30k-$150k/year ACV |
| **Implementation** | $15,200 (one-time) | $15k-$50k (vendor PS or partner) |
| **Hosting** | $20-$50/month (your VM) | Vendor's cloud (included) |
| **Model API cost** | $500-$2k/month (your contract) | Bundled in license |
| **Engineering hours** | 5-10/month steady-state | <1/month (vendor handles) |
| **Auditor uplift** | $0-$5k (most don't change) | Vendor provides SOC 2 report |
| **Customization** | Full source access | Vendor's roadmap + change requests |
| **Lock-in** | None (your data, your DB) | High (vendor data model) |
| **Year 1 total** | **$32k-$67k** | **$50k-$200k** |
| **Year 2-3 total** | **$18-50k/year** | **$30k-$150k/year** |

The closegate cost is **lower than any commercial vendor** for teams
that already have an engineering function. For teams without
engineering, the gap narrows significantly — you'd hire a fractional
engineer, which is a $6-10k/month role.

## When closegate isn't the right answer

To be honest about the limits:

### You don't have an engineering function

The implementation + ongoing engineering hours aren't optional. If
your team is "the controller plus an outsourced bookkeeper", a
commercial vendor is the right choice — pay the license, get the
attestation report, focus on accounting.

closegate is for teams where:

- You have ≥1 internal engineer who can do the install + customize
- You'd rather own the source than rent the controls
- You expect to extend the framework with your own workflows over
  time

### You need a turnkey audit attestation

closegate's library is unattested. Your *deployment* of closegate
becomes part of your SOC 2 / ISO 27001 scope, but you do that work
yourself. If you need "we have a SOC 2 Type 2 report we can hand
to procurement on day 1", a commercial vendor is the answer.

### You need 24/7 vendor support

closegate is community-maintained (currently solo-maintainer).
There's no support SLA. If your close-week breaks at 2am, you're
debugging it. Commercial vendors have on-call support; that's part
of what you're paying for.

For most pre-IPO companies, this is acceptable — close-week breakage
is rare, and your engineering team would debug it anyway. For
post-IPO or regulated entities, the SLA matters more.

## The "build vs buy vs adopt" framing

The traditional CFO question is **build vs buy**. closegate
introduces a third option:

| Option | Cost | Time | Risk | Lock-in |
|---|---|---|---|---|
| **Build internal from scratch** | 2-3 engineers × 6 months = ~$300k | 6-9 months | High (you rebuild the policy gate; most teams underestimate the audit work) | None (you own it) |
| **Buy commercial** | $50-200k/year | 6-12 weeks | Low (vendor handles) | High (vendor data model) |
| **Adopt closegate** | $32-67k year 1 | 8-12 weeks | Medium (open-source pre-1.0) | Low (your data, your DB) |

Adopt-closegate is the right answer for teams that have been
considering "build" but want to amortize the controls layer across
the OSS community.

## Hidden costs (be honest about these too)

### Internal-IT review

Most companies require an internal-IT review before deploying any
new infrastructure. closegate's review is straightforward (it's a
small Python service + SQLite + a Vue UI), but plan on 2-4 weeks
elapsed time if your IT team is busy. Budget a few engineering
hours for security questionnaires.

### Anthropic budget overruns

LLM costs scale with usage. If your team starts using the agent
heavily — for ad-hoc queries, exploratory analysis, etc. —
costs can climb. Set a monthly budget cap on the Anthropic
console; alert at 80% spend. Most teams hit a steady state at
$500-$1500/month after the first quarter.

### Pre-1.0 framework risk

closegate is pre-1.0. Breaking changes happen between minor
versions (per the [versioning policy](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md#versioning-policy-pre-10)).
You'll spend time on upgrades — typically 2-4 hours per minor-
version bump for the first few. The v1.0 release stabilizes this;
until then, treat closegate like any other pre-1.0 dependency.

## The bottom line

For a Series A B2B SaaS with internal engineering:

- **Year 1 total:** ~$45-60k (implementation + ops + minor compliance)
- **Steady state:** ~$25-40k/year
- **Comparable commercial vendor:** ~$80-180k/year

closegate saves $40-140k/year for teams that have the engineering
arm to operate it. If you don't have that arm, the math flips.

## Where to go next

- [ROI calculator](roi-calculator.md) — interactive back-of-envelope
- [Pitch deck](pitch-deck.md) — the higher-level CFO story
- [Risk register impact](risk-register-impact.md) — the AI-risk
  conversation
- [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md) — what
  the implementation hours buy you
