---
title: closegate year-end close runbook — annual audit and 10-K prep
description: The closegate year-end close runbook. Annual audit triggers, tax cuts, compensation accruals, 10-K disclosure prep, and the year's biggest control review.
schema_type: HowTo
---

# Operations — year-end close

<div class="answer-box" markdown>
**Run your year-end close with closegate** — the biggest close of the
year. Stack the [quarterly close](quarterly-close.md) on top of the
[monthly close](monthly-close.md), then add the year-end work below:
annual audit triggers, tax-year cuts, compensation accruals and bonus
calculations landing in the GL, and 10-K or annual-report preparation.
</div>

## What's different about year-end

- Annual audit triggers — the full statutory cycle, not just review.
- Tax year cuts on (or near) this date.
- Compensation accruals + bonus calculations land in the GL.
- 10-K disclosure (public co) or annual-report (private co)
  preparation starts the day after.
- Many of the most expensive errors that surface in audit happened
  earlier in the year and only get caught in the year-end review —
  so audit traceability over the **full year** matters.

## Pre-close (last week of November / mid-December)

- [ ] Engage external auditor formally. Use the
  [walkthrough script](../for-auditors/walkthrough-script.md) as
  the kickoff session.
- [ ] Confirm `policy.yaml` version that will be in effect at year-
  end matches what the audit committee approved. If a mid-year
  change happened, the audit log shows the version hash on every
  per-period decision — surface this explicitly to the auditor.
- [ ] **Audit log integrity verification for the full year.**
  ```sh
  closegate-engine audit verify
  # then sample 12 random dates across the year and pull each
  # day's events; confirm hash-chain continuity per row
  ```
- [ ] **Long-form eval review.** Trend the full year's eval numbers.
  Document any quarter where they dipped + what was done.
- [ ] **Backup-pipeline drill.** Restore a random period's `recon.db`
  from cold storage to a staging env; confirm `audit verify` passes
  on the restored DB. Annual exercise.
- [ ] **Identity attestation.** Walk the full year's `actors` table
  with the CISO; confirm every actor that was active during the
  year still maps to a real IdP identity. Stale service accounts
  get rotated.

## During-close additions

Do [monthly close](monthly-close.md) + [quarterly close](quarterly-close.md),
plus:

- [ ] **Compensation accruals review.** These are typically
  sensitive accounts (`tier_override: T2`). The anomaly panel will
  flag postings; the controller cross-references against the
  payroll system's year-end report.
- [ ] **Tax provision review.** Often a separate workflow but the
  posting goes through the same gate. Above-materiality items get
  flagged the same way as anything else.
- [ ] **Foreign-currency translation snapshot.** Holdcos: pin the
  FX rates used at year-end + document the policy
  (period-end-spot vs. average vs. closing-rate). The audit log
  records the rate used per transaction; the policy doc explains
  the choice.

## Post-close (January)

- [ ] **Year-end snapshot** in cold storage. Tag as
  `recon-2026-YEAREND.db`. This is the auditor's primary artefact.
- [ ] **Full audit-evidence package generation.** Run all
  [PBC list](../for-auditors/sample-pbc-list.md) items with
  whole-year date ranges. Stash in the agreed audit-folder
  convention.
- [ ] **Audit fieldwork support.** During audit fieldwork (typically
  Feb–March), respond to auditor sample requests within 1 business
  day. Most should be served from already-staged audit-evidence
  outputs.

## What auditors typically ask at year-end

In addition to the quarterly asks:

- A **statistical sample** of confirmed matches (typically 60-80
  items per major account, randomly drawn across the year). The
  sample-pull is one closegate query per account.
- **Walk through 2-3 above-materiality matches** in glass-box replay,
  end-to-end. The auditor wants to see the full reasoning chain +
  the policy clause that authorised approval.
- **List of every `POLICY_VIOLATION` event** during the year + how
  it was resolved. Auditors care about the refusals, not just the
  approvals — refusals are evidence the gate worked.
- **All actor identities active during the year**, with the
  per-actor count of T2/T3 transitions. Concentration risk surfaces
  here (e.g. one person did 80% of all approvals).
- **Backup + restore test evidence.** Confirms the audit log is
  recoverable across the retention window.

## What goes wrong + how to handle it

- **Backlogged exceptions from prior periods.** Year-end is the
  forcing function — clear them, write them off (separate journal
  process), or formally carry forward with a controller-signed
  rationale.
- **Policy revision mid-year.** Document the version-hash transition
  in your audit-committee minutes. The audit log shows the
  transition automatically; the minutes explain the *why*.
- **Auditor finds a control gap.** Often the framework's policy
  surface is broader than the team configured. The fix is usually
  a `policy.yaml` change — applied via
  `closegate-engine policy-migrate` so the change itself is
  audit-logged.

## After audit signoff

- File the audit-evidence folder permanently. Adopters typically
  archive at year-end-plus-7-years per SEC 17 CFR 240.17a-4.
- Update the [risk register](../for-cfos/risk-register-impact.md)
  if anything material came out of audit findings.
- Schedule the next year's policy review for week 1 of the new
  year.

## See also

- [Monthly close runbook](monthly-close.md)
- [Quarterly close](quarterly-close.md)
- [Audit season](audit-season.md)
- [SOC 2 readiness](../about/soc2-readiness.md)
