# closegate-policy

The policy chokepoint for finance AI agents.

This package is the headline of the [closegate](https://github.com/closegate/closegate) framework: every state-changing action by an agent flows through one transactional gate that enforces:

- **Tier-based automation routing** (T0/T1/T2/T3 per NIST AI RMF reversibility classification)
- **Segregation of Duties** (proposer ≠ confirmer)
- **Materiality thresholds** with auto-escalation
- **Account sensitivity tiers** with mandatory HITL
- **Tamper-evident audit log** (append-only, hash-chained — coming)
- **Per-actor identity** (humans, engines, LLMs distinguished)

It also ships the **money + time correctness layer** that any finance code in the Python ecosystem can use:

- `closegate_policy.money` — Decimal-only `Money` and `Currency` types (ISO 4217 + crypto registry), boundary-only rounding (ROUND_HALF_EVEN default, ROUND_HALF_UP for IRS reports), per-currency precision
- `closegate_policy.calendar` — per-entity business-day calendar enum (`US_FEDERAL`, `US_NYSE`, `US_SIFMA`, `EU_TARGET2`, `UK_BACS`, `JP_BOJ`, `CIVIL_<ISO_2>`) with adapters over `holidays` and `pandas_market_calendars`
- `closegate_policy.clock` — single source of `gate_now_utc()` for tests + production; `fake_now()` for deterministic testing

Status: **alpha**. The gate, audit, identity, tier, and FSM modules land in milestone M0.4; this initial release ships the money + calendar + clock primitives those modules depend on.
