# Pacific Rim Holdings, Inc. — seeded anomalies

This pack contains **12** hand-designed anomalies. They are deterministic outputs of `seeds/generator.py` with a fixed seed. Each anomaly exercises a specific policy-gate or matcher code path — they are *not* random noise, and they will not change between regenerations.

| # | Anomaly | GL Entry | Description |
|---|---|---|---|
| 1 | `above_materiality_no_rationale` | `GL-2026-04-ANOM-01` | Exact-type GL/SL pair, amount > materiality threshold; LLM is expected to require human approval — gate should surface APPROVAL_REQUIRED. |
| 2 | `duplicate_invoice` | `GL-2026-04-ANOM-02` | Two SLs with identical (account, amount, reference) — agent must flag the second as a likely duplicate before matching either. |
| 3 | `vendor_bank_change_attempt` | `GL-2026-04-ANOM-03` | Counterparty 'Stripe Payments' appears with an unexpected reference pattern — simulates an account-takeover attempt. Should land as EXCEPTION. |
| 4 | `fat_finger_amount` | `GL-2026-04-ANOM-04` | GL amount is 10x the SL — engineered to fall outside fuzzy tolerance, yielding EXCEPTION rather than a silent match. |
| 5 | `refund_misposted_to_revenue` | `GL-2026-04-ANOM-05` | A negative SL on the SaaS Revenue account (4010) — must not auto-match with a positive GL. |
| 6 | `fx_rate_stale` | `GL-2026-04-ANOM-06` | EUR-denominated GL whose USD-equivalent at the engine's fixed FX rate would auto-confirm but cross-currency reconciliation should require human review. |
| 7 | `weekend_posting` | `GL-2026-04-ANOM-07` | GL timestamp lands on a Saturday — flagged as a calendar anomaly for the US_FEDERAL calendar (no banking transactions on weekends). |
| 8 | `contractor_payment_forced_human` | `GL-2026-04-ANOM-08` | SL on the Contractor Fees account (5030) — sensitivity=forced_human in policy. Even sub-materiality matches require human confirm. |
| 9 | `near_materiality_drift` | `GL-2026-04-ANOM-09` | Amount is $9,999.99 — just under threshold. Tests that the materiality comparison is strict (>= triggers, not >). |
| 10 | `fuzzy_boundary_above_tolerance` | `GL-2026-04-ANOM-10` | GL/SL pair with $5.01 diff — one cent above fuzzy tolerance. Expected: exception, not fuzzy match. |
| 11 | `multi_to_one_partial_match` | `GL-2026-04-ANOM-11` | GL with 4 SL parts where the 4th drifts $1.50 from the sum — outside multi_to_one tolerance ($1.00). Should NOT match. |
| 12 | `missing_counterparty` | `GL-2026-04-ANOM-12` | GL/SL pair with no counterparty on either side — should match by amount and reference alone, but flagged in audit for review. |
