# AP synthetic data — seeded anomalies

Generated deterministically with `--seed 42`. Each anomaly exercises a specific `MatchOutcome` failure path; closegate's deterministic matcher should classify each correctly without LLM involvement.

| # | Anomaly | Invoice | Description |
|---|---|---|---|
| 1 | `price_variance` | `INV-2026-04-ANOM-PRC-01` | Vendor invoiced at 10% above PO unit price — outside the 0.5% tolerance. Expected outcome: PRICE_VARIANCE → T2 HITL. |
| 2 | `quantity_variance` | `INV-2026-04-ANOM-QTY-01` | Invoiced quantity is 50% above received quantity — over-billing. Expected outcome: QUANTITY_VARIANCE → T2 HITL. |
| 3 | `po_not_found` | `INV-2026-04-ANOM-NOPO-01` | Invoice references PO-MISSING-9999 which doesn't exist in the buyer's PO ledger. Expected outcome: PO_NOT_FOUND → T2 HITL. |
| 4 | `gr_not_found` | `INV-2026-04-ANOM-NOGR-01` | Vendor invoiced before goods were received — no GR exists yet. Expected outcome: GR_NOT_FOUND → T2 HITL. |
| 5 | `vendor_mismatch` | `INV-2026-04-ANOM-VEN-01` | Invoice claims vendor VEN-CON-002 but PO is for VEN-CON-001. Expected outcome: VENDOR_MISMATCH → T2 HITL. |
| 6 | `vendor_bank_change` | `INV-2026-04-ANOM-BANK-01` | Invoice bank IBAN differs from vendor master — likely account-takeover. Expected outcome: VENDOR_BANK_CHANGE → T2 HITL with out-of-band verification required. |
