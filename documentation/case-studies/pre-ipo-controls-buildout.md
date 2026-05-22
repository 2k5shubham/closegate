---
title: Case study — pre-IPO controls buildout
description: How a late-stage SaaS ($80M ARR, 500 people, 18 months from IPO) used closegate to close 11 Big-4 audit gaps around ungoverned AI use in finance.
---

# Case study — pre-IPO controls buildout

<div class="answer-box" markdown>
**Composite narrative.** A late-stage SaaS ($80M ARR, ~500 people, ~18
months from a potential IPO window) had just transitioned to a Big-4
auditor in anticipation of S-1. The first quarterly review surfaced 11
control gaps — three of them specifically about ungoverned AI tool
usage (Claude for FP&A commentary, custom GPTs for journal coding).
This is how the controller closed those gaps with closegate.
</div>

## The company

- Late-stage SaaS; $80M ARR; ~500 people; ~18 months from a
  potential IPO window.
- Finance team of 14: 1 CFO, 1 VP Finance, 1 controller, 2 senior
  accountants, 4 staff, 2 FP&A, 1 internal audit lead, 1 SOX
  readiness consultant (contractor), 1 finance ops.
- ERP: NetSuite OneWorld (multi-subsidiary).
- Audit: just transitioned from regional firm to Big-4 in
  anticipation of S-1.
- Existing tools: BlackLine for close, Tabs for AR, Ramp for
  spend.

## The problem

The Big-4 audit team's first quarterly review (Q3 of pre-IPO
year) surfaced 11 control gaps. Three were specifically about AI
tool usage that had crept in across the team without governance:

1. The FP&A team had been using Claude for variance commentary —
   the commentary was getting embedded in board materials with no
   record of which model produced it or when.
2. The controller had been using a custom GPT for journal-entry
   coding suggestions — no audit trail of which suggestions were
   accepted or rejected.
3. The internal audit lead had built a sample-selection tool that
   used an LLM to pick "interesting" samples — no documentation
   of the prompt or model.

None of these were the headline finding, but the audit team
flagged them together as "agentic AI usage without controls" —
which would block the IPO readiness signoff.

The CFO's mandate: bring AI tool usage in finance under audit-grade
control within 6 months, without slowing down the team that was
already using it productively.

## What they did

A staged closegate rollout focused on the **policy gate** as the
control surface — not on replacing tooling.

### Months 1–2: gate the controller's JE coding

- Wrapped the controller's existing GPT-based coding tool with the
  `closegate_policy` standalone pip package. Every coding
  suggestion → propose_match-style audit row keyed to the
  controller's actor id + the model version + the session.
- No workflow change for the controller; she didn't notice the
  difference except that her tool now had an audit trail.
- Audit team got their first artefact: a queryable log of every
  AI-suggested coding from the prior month.

### Months 3–4: gate the FP&A variance commentary

- FP&A team's Claude usage was wrapped in a thin MCP server using
  closegate's audit primitives. Each variance commentary
  generation → audit row with prompt template hash + model +
  session.
- Board materials now footnoted: "AI-generated commentary; full
  prompt + model version available in the audit log."
- Audit team: ✓ ("we can answer where this number / phrase came
  from").

### Months 5–6: gate the sample-selection tool

- Same pattern. The internal-audit lead's tool now logs prompt +
  selection criteria + model.
- Bonus: surfaced an interesting bias in the selection (the LLM
  was systematically over-selecting recent transactions). Fixed
  the prompt; audit-logged the fix.

### Months 7–9: stand up the reconciliation workflow

- Now that the policy gate was familiar to the team, brought the
  full reconciliation workflow online (BlackLine still owned the
  workflow; closegate owned the AI-mediated decisions on the long
  tail).
- See the [moving from BlackLine](../adoption/moving-from-blackline.md)
  co-existence pattern for the integration shape.

### Months 10–12: audit-readiness signoff

- Big-4 audit team's second quarterly review: control gaps closed.
- SOX readiness consultant signed off on the AI-tool governance
  layer.
- The
  [auditor one-pager](../for-auditors/one-pager.md) and
  [control mapping](../for-auditors/control-mapping-detailed.md)
  became reusable artefacts for the eventual S-1 process.

## Outcomes

- **0 of 11 original control gaps remaining**; the AI-tool
  governance gaps closed without touching the other 8 (which had
  their own remediation plans).
- **3 distinct AI workflows under audit control** — JE coding,
  FP&A commentary, audit sample selection. None of these existed
  before; closegate brought them into the audit surface without
  killing them.
- **Audit-readiness signoff** in line with the original timeline.
- **S-1 prep accelerated** because the controls narrative for
  AI usage was already documented.

## What they kept

- BlackLine for close (full breadth still preferred).
- All existing AI tools (Claude, custom GPT) — wrapped, not
  replaced.
- Tabs + Ramp untouched.

## What surprised them

- **The standalone `closegate_policy` package was the unlock.**
  They thought they needed the full reconciliation engine; they
  actually only needed the gate primitive for the first 6 months.
- **Audit team became advocates.** Once the audit-log glass-box
  was demonstrated on one workflow, the audit team started asking
  "can we put this on X too?" rather than the typical resistance
  pattern.
- **Engineering cost was lower than expected.** ~40 engineering
  hours total to wrap three workflows. The framework's adapter
  patterns kept each integration small.

## What they'd do differently

- Brief the audit committee earlier. They held the briefing in
  month 4; the right time was month 1.
- Use the
  [pitch deck](../for-cfos/pitch-deck.md) as the kickoff template;
  they reinvented it.
- Set up the eval harness on day 1, not on month 6. The
  eval-trend graph turned out to be the most-cited evidence in
  the audit-team conversations.

## What's next for them

- Post-IPO: contribute back a public-company-SOX starter policy
  that wraps the lessons learned.
- Internal audit lead joining the closegate community RFC group
  to push for richer sample-selection primitives.

## See also

- [SaaS startup case study](saas-startup-50-person.md)
- [Multi-entity international case study](multi-entity-international.md)
- [Public company SOX starter policy](../policy-library/starter-policies/public-company-sox.md)
- [Risk register impact](../for-cfos/risk-register-impact.md)
- [SOC 2 readiness](../about/soc2-readiness.md)
