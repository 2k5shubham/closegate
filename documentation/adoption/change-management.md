---
title: Change management for a closegate rollout
description: How to introduce closegate to your finance team without losing them — the people-side companion covering risks, communications cadence, and trust-building moves.
---

# Change management

<div class="answer-box" markdown>
**Change management is the people-side of a closegate rollout.** The technology is the easy part; the team's trust in the new process is what makes the pilot succeed or fail. This page covers the four people-side risks (deskilled controllers, over-trusting juniors, audit-committee anxiety, auditor pushback), the communications cadence at four key moments, and the framing moves that keep judgment elevated rather than displaced.
</div>

How to introduce closegate to your finance team without losing them.
The technology is the easy part; the team's trust in the new process
is what makes the pilot succeed or fail.

This page is the people-side companion to the
[30/60/90 pilot plan](30-60-90-pilot-plan.md).

## The four people-side risks

| Risk | Symptom | Mitigation |
|---|---|---|
| **Senior controller feels deskilled** | "The AI is doing my job" | Frame as judgment-elevation: AI handles the easy 60%, your senior keeps the 40% that needs experience |
| **Junior staff over-trust the agent** | "If the AI proposed it, it must be right" | Shadow-run for 30+ days before any real go-live; build the "audit replay" muscle |
| **Audit committee thinks AI = risk** | Hesitant questions in board meetings | Hand them [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) and the [auditor one-pager](../for-auditors/one-pager.md) before they ask |
| **External auditors push back** | "Where's the SOC 2 report on this?" | The framework isn't certified; the *deployment* is. Walk them through the verbatim rule text + audit replay early — Week 9 of the pilot, not Week 13 |

## Communications cadence

A defensible pilot communicates upward at four moments:

### Before Day 1 — the kickoff memo

A one-page memo from the controller to the audit committee + CFO
covering:

- What closegate is (link to [What is closegate?](../for-finance-teams/what-is-closegate.md))
- Why now — pressure on close cadence + AI-risk-register pressure
- The 30/60/90 plan in three sentences
- The exit criteria for go-live (not "we tried it" — concrete pass
  rates)
- Who's accountable (the controller; the maintainer is not)

### Day 30 — the shadow-run review

A one-page summary covering:

- Headline number: agreement rate between agent and analyst
- Top 3 categories of disagreement (and which side was right)
- Policy tunings being made
- Go/no-go for the 60-day phase

If you cannot reach 95% agreement at day 30, do not proceed. Run
another 30-day shadow with the tuned policy.

### Day 60 — the side-by-side memo

A one-page summary covering:

- Wall-clock time saved during the parallel close
- Exception count vs prior periods
- Audit-log completeness (verbatim rule on every blocked event)
- Failure-mode hunting results (any bypasses? always: no)
- Recommended go-live date (or another 60-day extension)

### Day 90 — the audit-walkthrough memo

A one-page summary covering:

- The audit-walkthrough package (handed to external auditor at day 70)
- AI risk register entry approved by CISO
- Production hardening checklist completed
- Go-live decision

These memos are short on purpose. Long memos don't get read.

## Roles + RACI

The pilot needs four named roles. They can overlap (a small team has
the controller wearing two hats), but each must have one accountable
person.

| Role | What they do | Typical FTE |
|---|---|---|
| **Champion** | Drives the pilot day-to-day; uses the UI; tunes the policy; answers team questions | Senior accountant (~25% time during pilot) |
| **Engineering owner** | Wires the data adapters; keeps the deployment running; investigates failures | Internal engineering lead (~15% time during pilot, ~5% steady-state) |
| **Audit liaison** | Briefs internal + external audit; manages the walkthrough package | Controller (~5% time) |
| **Executive sponsor** | Resolves ambiguity; communicates upward; protects the pilot from organizational pressure | CFO or VP Finance (~2 hours/month) |

The maintainer (closegate itself) is **not** a role. closegate is
software you adopt, not a vendor you hire.

## Training

The team needs three skills, in order:

### 1. Reading the audit log (week 1)

Every team member who'll touch the system should be able to:

- Pull an audit trail for a specific match
- Identify the verbatim rule text on a blocked event
- Distinguish `MATCH_CONFIRMED` from `APPROVAL_REQUIRED` from `POLICY_VIOLATION`

A 30-minute walkthrough using the demo's Workspace tab does this. The
[Approve your first match](../tutorials/approve-your-first-match.md)
tutorial is the script.

### 2. Approving via the UI (week 2)

The champion + senior accountants need to be able to:

- Open a pending match, read the diff, approve or reject
- Provide a meaningful rationale on above-materiality confirms
- Recognize when to escalate to the manager (T3 dual-approval)

The [HITL approvals](../concepts/hitl-approvals.md) concept page is
the reading.

### 3. Editing the policy (week 4+)

The champion (only) needs to be able to:

- Read `policy.yaml` and explain each section to a colleague
- Edit materiality thresholds, account sensitivity, rule text
- Know when a change requires audit-committee approval (any
  materiality change; any new constraint_hard_rule)

The [Write your first policy rule](../tutorials/write-your-first-policy-rule.md)
tutorial walks through this.

## Common objections + responses

### "The auditors will hate this"

Two answers:

1. **They won't, if you walk them through it early.** Hand them
   [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) + the
   [auditor one-pager](../for-auditors/one-pager.md) at day 70.
   Schedule a 60-min walkthrough at day 80. By the time they're
   testing your controls, they've already evaluated the
   architecture.
2. **They'll like the verbatim-rule-text discipline.** Most agent-
   driven systems are black boxes; closegate gives auditors better
   evidence than your current spreadsheet-based reconciliation
   process.

### "What if the LLM hallucinates?"

The gate doesn't care. The LLM can hallucinate all it wants — every
state change goes through `policy.gate(...)` which enforces SoD,
materiality, and account-sensitivity rules server-side. The LLM has
no path to bypass these. See
[Segregation of duties](../concepts/segregation-of-duties.md).

### "What if the policy is wrong?"

Then your team's actual practice was wrong before closegate too —
you just couldn't see it. closegate's verbatim-rule-text discipline
makes the policy *visible*; reading the audit log for a week is
often when controllers find their first mis-stated rule.

The fix is a `policy.yaml` PR, not a code change. Audit committee
reviews per their normal cadence.

### "What if Anthropic changes the model?"

The audit row does not record the model version yet
([#21](https://github.com/esploro-group/closegate/issues/21)); the agent service records it per
session. Re-run the eval harness against frozen seed data before each
model upgrade. If
the new model behaves differently in a way you care about, the eval
catches it before deployment.

Pin the model version in `CLOSEGATE_AGENT_MODEL` rather than using
"latest" aliases. See [SECURITY.md threat T3](https://github.com/esploro-group/closegate/blob/main/SECURITY.md).

### "Can we keep our existing tools?"

Yes. closegate ingests from CSV, JSON, and any source you wrap with
the `IngestionAdapter` Protocol. Your NetSuite / QuickBooks / Stripe
stays in place; closegate sits in front of the reconciliation step.
The M3 vendor adapters automate the export step; until then, daily
CSV exports work fine.

## Wind-down criteria

If the pilot fails, what does that look like?

- Agreement rate < 90% at day 30 after policy tuning → policy is wrong
  or the data isn't ready; pause and address
- Any gate bypass at day 60 → critical security issue; halt and report
- Wall-clock time *increases* at day 60 → the team is over-using HITL;
  recalibrate materiality + sensitivity
- Audit committee says "no" at day 90 → defer, address concerns,
  reconsider in 6 months

closegate is designed to run in shadow mode indefinitely. There's no
pressure to go-live; a 6-month shadow that produces good evidence is
better than a rushed go-live that produces audit findings.

## Where to go next

- [30/60/90 pilot plan](30-60-90-pilot-plan.md) — the technical track
- [Stakeholder briefing](stakeholder-briefing.md) — slide deck for the audit committee
- [Pilot success criteria](pilot-success-criteria.md) — what passes vs fails
- [Data readiness checklist](../concepts/where-data-comes-from.md#the-data-readiness-checklist)
