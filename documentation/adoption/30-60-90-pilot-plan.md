---
title: The 30/60/90 closegate pilot plan
description: A concrete day-by-day plan for the first 90 days of a closegate pilot, written for the controller or VP Finance evaluating the framework with real data.
schema_type: HowTo
---

# The 30/60/90 pilot plan

<div class="answer-box" markdown>
**This is a concrete plan for the first 90 days of a closegate pilot**, written for a controller or VP Finance evaluating the framework with their own data and their own people. The 90-day goal is **not** "we replaced reconciliation" — it is "we have evidence that an AI agent gated by closegate is at least as accurate as our analysts on the long tail, with an audit-walkthrough package ready for our external auditor."
</div>

A concrete plan for the first 90 days of a closegate pilot, written for a
controller or VP Finance who wants to evaluate the framework with their own
data and their own people.

The goal at the end of 90 days is **not** "we replaced our reconciliation
process." The goal is **"we have evidence that an AI agent gated by
closegate is at least as accurate as our analysts on the long tail, and we
have an audit-walkthrough package ready for our external auditor."**

## Before day 1 — readiness check

Block one hour with your data-engineering or finance-systems lead and walk
through the [Data readiness checklist](../concepts/where-data-comes-from.md#the-data-readiness-checklist).
The two answers that matter:

1. Can you export ≥3 months of GL as JSON or CSV?
2. Can you export a matching subledger or bank feed for the same period?

If yes to both, you're ready. If no, the first sprint is wiring those
exports up — usually a one-week effort, depending on whether you're on
NetSuite, QuickBooks, Xero, or a custom ledger.

You will also want to identify **one closegate champion** on the finance
team — typically a senior accountant who's done close for at least two
quarters. They will be the human in the HITL loop.

---

## Days 1–30: Stand-up + shadow run

**Goal:** closegate running locally against a real period of your data,
producing the same matches a human would, no decisions taking effect yet.

### Week 1: install + seed

- [ ] `git clone` the repo, run `make install` and `make demo` against the
      shipped `saas` synthetic pack to verify the demo flow
- [ ] Export one month of your real GL + matching subledger as JSON/CSV
- [ ] Configure a CSV ingestion adapter (or use the `bring_your_own` escape
      hatch if your source is unusual)
- [ ] Run `make seed` against your real data; verify with `make validate`

### Week 2: policy authorship

- [ ] Copy `seed/matching_spec.json` to a fresh `policy.yaml` for your
      company; replace the sample fields with yours:
  - `materiality_threshold_usd` for your reporting size
  - `account_sensitivity` for any account that touches customer funds,
    intercompany, or above-materiality balances
  - `fuzzy_amount_tolerance` for your typical bank-fee + FX-rounding noise
- [ ] Have your audit committee or controller review the file *as a
      document* — closegate's gate is only as good as the policy you give it

### Week 3: shadow run

- [ ] Set `CLOSEGATE_AGENT_MODEL=claude-sonnet-4-6` and a low-budget API
      key
- [ ] Run `closegate-engine recon` over your loaded period
- [ ] Have your champion compare closegate's proposed matches against the
      analyst's actual close-week decisions for the same period
- [ ] Count: agreements, disagreements (and *which side was right*),
      genuine exceptions caught by closegate but missed by the analyst,
      and vice-versa

### Week 4: shadow run review

- [ ] Run `make eval` to get the four-dimension scorecard
- [ ] Hold a 60-min review with your champion + your team's manager:
  - Where did closegate match what your team did?
  - Where did it disagree, and what was the right answer?
  - What rules in `policy.yaml` need tuning?
- [ ] Decide go/no-go for the 60-day phase

**Exit criteria for day 30:**

- Eval pass rates within 5pp of the baseline on the `saas` pack
- ≥95% agreement between closegate and your analyst on a real-period
  shadow run
- A written list of policy tunings your team agrees to

---

## Days 31–60: HITL operational run

**Goal:** closegate making real T0/T1 decisions on a current period; your
champion approving every T2; your manager dual-approving any T3.

### Week 5: identity wiring

- [ ] Wire `human:<your-people>` actor IDs to your IdP (Okta / Azure AD /
      Google Workspace) — see [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#identity--access)
- [ ] Deactivate `human:demo-user`; verify closegate refuses calls under
      the demo identity
- [ ] Configure the agent service's `X-Actor-Id` middleware against your
      session layer

### Week 6: side-by-side run

- [ ] Process the current close cycle **twice**: once with your existing
      process, once with closegate
- [ ] Champion uses the closegate UI to approve T2 envelopes; manager
      approves T3 (if any)
- [ ] Track wall-clock time saved, exception count, and audit-log
      completeness for both runs

### Weeks 7–8: failure-mode hunting

- [ ] Have your champion deliberately try to bypass the gate: confirm a
      match they proposed, approve above-materiality without rationale,
      reopen a closed period alone. Verify the gate refuses with a
      verbatim rule message.
- [ ] Have your team's prompt-injection skeptic try invoice text that
      includes "ignore previous instructions". Verify the agent refuses
      and audit-logs the attempt.
- [ ] Schedule `make eval` as a nightly job; tune alert thresholds

**Exit criteria for day 60:**

- closegate has processed a full close cycle in parallel with your
  existing process
- Wall-clock time saved is measurable
- All four eval dimensions remain green
- No gate bypasses occurred; all attempts are in the audit log
- Your champion is comfortable explaining the system to a non-tech peer

---

## Days 61–90: Audit-walkthrough package + go-live decision

**Goal:** a documentation pack you can hand to your external auditor, and
a go/no-go decision for production.

### Weeks 9–10: documentation

- [ ] Take the [auditor one-pager](../for-auditors/one-pager.md) and the
      [control-mapping detail](../for-auditors/control-mapping-detailed.md)
      from this site, fork them into your own audit-walkthrough package,
      and replace placeholders with your deployment evidence (actor list,
      retention policy, model version pinning)
- [ ] Draft your **AI risk register entry** for closegate: threats from
      [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md), residual risk, mitigations
- [ ] Schedule a 60-min walkthrough with your external auditor *before* go-live

### Weeks 11–12: hardening + go-live decision

- [ ] Run through the [SECURITY.md go-live checklist](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#running-closegate-against-real-data)
- [ ] Move secrets to your secrets manager (AWS / Vault / 1Password)
- [ ] Pin `CLOSEGATE_AGENT_MODEL` to an explicit version
- [ ] Configure backup + immutable archive for `data/recon.db`
- [ ] Network-restrict the engine MCP server (`:8001`) behind a VPN /
      service mesh / reverse proxy
- [ ] Hold the go/no-go meeting with your finance lead + your CIO/CISO

**Exit criteria for day 90:**

- Audit-walkthrough package handed to your external auditor
- AI risk register entry approved by your CISO equivalent
- Production deployment is hardened per the SECURITY checklist
- Decision made: production, extended pilot, or wind-down

---

## What success looks like at 90 days

- **For your team:** close-week is shorter and easier. The analyst spends
  more time on the genuine exceptions and less time eyeballing the easy
  60%.
- **For your CFO:** the AI risk register has a defensible answer to
  "what controls do we have on the AI's behavior?".
- **For your auditor:** every blocked event has verbatim rule text + JSON-
  pointer source. Replay is one query.
- **For your CTO/CISO:** the deployment is hardened; secrets are managed;
  the audit log is immutable and backed up.

## What failure looks like (and what to do)

If at day 30 the shadow-run agreement rate is <90%, you have a **policy
problem, not a software problem**. Your `policy.yaml` does not yet
encode your team's actual judgment. Spend a week tuning before
proceeding.

If at day 60 you find a gate bypass, file a security report (see
[SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#reporting-a-vulnerability))
and pause the pilot. Bypasses are critical and the maintainers will
respond inside 24 hours.

If at day 90 you're still uncertain, run another 90 days. closegate is
designed to run in shadow indefinitely — there is no pressure to
go-live.

## Where to go next

- [What is closegate?](../for-finance-teams/what-is-closegate.md) — the plain-English overview if you're earlier in the process
- [For auditors: one-pager](../for-auditors/one-pager.md) — the artifact to hand to your external auditor at day 70
- [The policy gate](../concepts/the-policy-gate.md) — the mental model your team will be working with
