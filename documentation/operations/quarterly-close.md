---
title: closegate quarterly close runbook — extra work at quarter-ends
description: The closegate quarterly close cadence layered on top of the monthly close. Reviewer involvement, 10-Q disclosure prep, and the extra checks for quarter-ends.
schema_type: HowTo
---

# Operations — quarterly close

<div class="answer-box" markdown>
**Run a quarterly close with closegate** by layering this cadence on
top of the monthly close every March / June / September / December (or
your team's fiscal-quarter equivalent). Reuses the
[monthly close runbook](monthly-close.md) for the period mechanics;
this page is the *extra* work that fires on quarter-ends — reviewer
involvement, disclosure prep, and tighter analytics.
</div>

## What's different about a quarter-end

Compared to a monthly close:

- **Auditor involvement increases.** Even between annual audits,
  reviewers usually want a snapshot at each quarter.
- **Disclosure requirements activate.** If you're a public company,
  the 10-Q triggers off this close.
- **Eval review is mandatory, not optional.** Quarterly is the
  rhythm at which you rotate the
  [automation comfort ladder](../adoption/automation-comfort-ladder.md).
- **Subsidiary consolidation** (holdcos) gets formal sign-off.

## Pre-quarter checklist (last week of the prior month)

- [ ] Audit team notified of close date + asked for any pre-close
  PBC additions. Use the
  [sample PBC list](../for-auditors/sample-pbc-list.md) as the
  starter.
- [ ] Eval review meeting scheduled with engineering + audit.
- [ ] Last quarter's resolved escalations + dismissed anomalies
  reviewed for patterns. If a vendor's bank-change attempts
  doubled, that's signal.
- [ ] Subsidiary controllers (if holdco) confirmed the multi-tz
  fold-or-hold rule for the period boundary. Document.
- [ ] Auditor walkthrough invite sent for the second week post-
  close. Use the
  [walkthrough script](../for-auditors/walkthrough-script.md) as
  the agenda.

## During-close additions to the monthly runbook

Do everything in [monthly close](monthly-close.md), plus:

- [ ] **Per-entity rollup** for every entity in scope. The AP queue's
  [per-entity breakdown](../workflows/ap-3-way-match/walkthrough.md)
  surfaces this for AP; recon needs a manual roll-up if you have
  multi-entity recon (rare today).
- [ ] **Consolidating-entity sweep.** Confirm intercompany matches
  balance across all entities; any unmatched intercompany line
  needs sign-off from both controllers.
- [ ] **Quarter-end snapshot** in cold storage. Tag the backup as
  `recon-2026-Q2-QUARTEREND.db` so future audit pulls can
  reproduce the exact state.

## Post-close (within 5 business days)

- [ ] **Eval review meeting.** Walk last 3 months' eval trend per
  dimension. Decide rung-changes on the
  [automation comfort ladder](../adoption/automation-comfort-ladder.md);
  document via `closegate-engine policy-migrate` so the audit trail
  records the rung-change.
- [ ] **Auditor walkthrough.** 60-min live demo using the
  [walkthrough script](../for-auditors/walkthrough-script.md).
- [ ] **Sample-pull preparation.** Run all
  [PBC list](../for-auditors/sample-pbc-list.md) items and stash in
  the audit-folder convention you use.
- [ ] **Subsidiary close certifications** (holdcos only). Each
  subsidiary controller signs off on their entity's per-entity
  rollup.

## What an auditor typically asks at quarter

Even between annual audits:

- Sample of 10 confirmed matches above materiality with full audit
  replay
- Sample of 5 above-threshold rejections with rationale
- Confirmation that `policy.yaml` hash didn't change un-documented
- All `VENDOR_BANK_CHANGE` outcomes and their resolution
- Aged-exception summary at end-of-quarter

All of these are auto-furnished from the audit log; see
[audit evidence package](../for-auditors/audit-evidence-package.md)
for the exact commands.

## What goes wrong + how to handle it

- **Quarter-end falls on a weekend.** The framework uses the
  declared `cutoff_time` in the entity's local timezone — weekends
  don't change the cutoff. The bank-side close shifts, surfaced as
  a multi-tz overlap window if you have entities on different
  calendars.
- **Eval pass-rate dropped during the quarter.** Don't close until
  the cause is understood. Most common: upstream account-code
  remapping at the source ERP. Fix at source, re-run eval, then
  close.
- **An auditor asks a question your audit log can't answer.** That's
  a closegate gap; file a GitHub issue with the exact ask. We
  prioritise audit-evidence gaps.

## See also

- [Monthly close runbook](monthly-close.md)
- [Year-end close](year-end-close.md)
- [Audit season](audit-season.md)
- [Walkthrough script](../for-auditors/walkthrough-script.md)
