# Roadmap

The closegate roadmap is published in two places. The
[`ROADMAP.md` in the repo root](https://github.com/closegate/closegate/blob/main/ROADMAP.md)
is the source of truth and is updated after each milestone. This page is a
finance-audience summary.

## Where we are

closegate is **alpha**. The reconciliation reference workflow is end-to-end
functional with 249 passing tests. The policy + money + calendar + state
machine primitives are in place. The remaining M0 work (gate-extraction
integration, atomic transactions with the outbox pattern, and the
clean-slate git re-init) is in progress.

## What's next, in order of impact for finance teams

1. **The mkdocs documentation site you're reading.** Tier 1 pages cover the
   non-technical adoption surface — concepts, workflow walkthroughs, the
   30/60/90 pilot plan, an interactive ROI calculator for CFOs, and a
   one-pager you can hand to your external auditor.

2. **UX upgrade** for the approval inbox: side-by-side diff drawer with the
   agent's reasoning, batch operations, glass-box audit replay, manager
   escalation, and KPI dashboard with multi-timezone close-window overlap
   warnings.

3. **AP 3-way match** as a second reference workflow — invoice ingestion,
   line-item coding, PO + goods-receipt match, payment-file generation.
   Cleanest possible SoD demo (requestor ≠ approver ≠ payer).

4. **Distribution channels** — Slack and Teams approval bots, MCP registry
   submission, `uvx closegate init` bootstrap, video tutorials.

5. **International expansion** (post-US-traction) — UK / EU / APAC
   jurisdiction policy libraries, localized documentation, BACS / TSE / NSE
   calendar adapters.

For the engineering-detailed milestones (M0..M5), see
[`ROADMAP.md`](https://github.com/closegate/closegate/blob/main/ROADMAP.md).

## How to influence the roadmap

closegate is pre-1.0 and the design surface is still settling. The fastest
path to influence is a GitHub issue with:

1. The use case (who you are, what your team is trying to do)
2. The smallest concrete change you'd like to see
3. What you've already considered

For finance teams: please mention the closest commercial vendor you've
evaluated (BlackLine, FloQast, Numeric, etc.) and what gap led you to
look at OSS. That signal helps the maintainer prioritize.

## How decisions get made today

The maintainer decides. After v1.0, decisions of moderate scope or above
will go through a lightweight RFC process modeled on Astro's stage-3
template.
