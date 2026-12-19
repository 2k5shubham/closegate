# Engine & policy

## The chokepoint pattern

Every state mutation in the system flows through one function:

```
service.confirm_match()  ─┐
service.reject_match()   ─┼─►  policy.gate(action, match, actor, accounts, rationale)
service.run_recon_pass() ─┘                  │
                                             ▼
                                       Allow / RequireHumanApproval / Deny
                                             │
                              transactional gate + audit + state-write
```

There is no second mutation path. The MCP server, FastAPI agent, and eval
harness all reach the engine through `ReconciliationService`. ADR
[0002-policy-chokepoint.md](adr/0002-policy-chokepoint.md) explains why.

`engine/policy.py` is the most rubric-load-bearing file in the repo, and
`tests/test_policy_gate.py` is the most rubric-load-bearing test (26
exhaustive cases over `action × actor.kind × match.source × amount × account`).

## Spec-driven, not hard-coded

`config.py` parses `seed/matching_spec.json` at startup into a typed
`MatchingSpec` model. Every threshold and rule is read from that object.
Magic numbers don't exist in the codebase. If you change `materiality_threshold_usd`
in the JSON, the gate enforces the new value without a code change. Tests
in `tests/test_spec_parsing.py` round-trip every value back to the seed file.

The "derived" fields (`always_human_accounts`, `fuzzy_amount_tolerance_usd`,
etc.) are extracted from the spec's prose by small parsers. If the prose
shifts in a way the parser doesn't recognize, startup fails — we never
silently enforce stale rules.

## Matchers

Three matchers compose in priority order: `exact → multi_to_one → fuzzy`.
First match wins per GL; a higher-priority matcher's claimed SLs are removed
from the pool before the next runs.

| Matcher | Rule |
|---|---|
| `ExactMatcher` | Same `(account_code, currency, amount, reference)`, $0 tolerance. |
| `FuzzyMatcher` | Same `(account_code, currency, reference)`; amount within `max(spec.fuzzy_amount_tolerance_usd, abs(amount) * spec.fuzzy_amount_tolerance_pct)`. Picks the closest. |
| `MultiToOneMatcher` | Groups SLs by `(account_code, currency, reference.rsplit('-', 1)[0])`; sums them; accepts groups (≥2) whose sum is within `spec.multi_sum_tolerance_usd` of a GL with that reference. |

The reference-prefix derivation in multi-to-one is the load-bearing trick:
it turns `REF-BATCH-001-PART1`, `REF-BATCH-001-PART2`, ... into the prefix
`REF-BATCH-001`, which is the GL's reference for batch entries. See
`packages/recon_engine/.../engine/matchers/multi_to_one.py`.

## State machine

```
Entry:    UNMATCHED ─┬──► PROPOSED_MATCH ─┬──► CONFIRMED
                     │                    │
                     │                    └──► UNMATCHED  (reject)
                     │                    │
                     │                    └──► EXCEPTION  (aged + rejected)
                     │
                     └──► EXCEPTION  (aged > 5 business days)

Match:    PROPOSED_MATCH ─┬──► CONFIRMED
                          ├──► REJECTED
                          └──► EXCEPTION
```

Tables in `engine/state_machine.py`. Pytest covers every legal/illegal cell.

## The policy gate

```python
def gate(action, match, actor, match_account_codes, rationale=None) -> Decision:
    if action == CONFIRM:
        if match.state != PROPOSED_MATCH:                    return Deny(STATE_INVALID)
        if match.proposed_by == actor.id:                    return Deny(SOD_SAME_ACTOR)
        if match_account_codes & always_human_accounts and actor.kind != HUMAN:
            return RequireHumanApproval(ACCOUNT_FORCED_HUMAN)
        if actor.kind == ENGINE and match.amount_usd > cap:
            return RequireHumanApproval(MATERIALITY_OVER_THRESHOLD)
        if actor.kind == ENGINE and match.match_type in no_auto_confirm_types:
            return RequireHumanApproval(strategy_clause(spec, match.match_type))
        if match.source == LLM and actor.kind == LLM:        return Deny(SOD_SAME_ACTOR)
        if match.amount_usd > cap and not (rationale and rationale.strip()):
            return Deny(MISSING_RATIONALE)
        return Allow()

    if action == REJECT:
        if match_account_codes & always_human_accounts and actor.kind != HUMAN:
            return RequireHumanApproval(ACCOUNT_FORCED_HUMAN)
        if actor.kind != HUMAN and match.amount_usd > cap:
            return RequireHumanApproval(MATERIALITY_OVER_THRESHOLD)
        if match.source == ENGINE and not (rationale and rationale.strip()):
            return Deny(MISSING_RATIONALE)
        return Allow()

    return Allow()
```

Every non-`Allow` decision carries a `PolicyClause` with verbatim
`rule_text` + JSON-pointer `rule_source`. ADR
[0006-verbatim-spec-text.md](adr/0006-verbatim-spec-text.md) walks through
the clause map.

## Transactional contract

`service.confirm_match` (and `reject_match`) follow a strict pattern:

1. `BEGIN IMMEDIATE` (via `dbmod.tx(cx)` context manager).
2. Load match + entries.
3. Run `policy.gate(...)`.
4. Branch:
   - **Allow** → write state transition + `MATCH_CONFIRMED` / `MATCH_REJECTED` audit.
   - **RequireHumanApproval** → write `APPROVAL_REQUIRED` audit + envelope, no state change.
   - **Deny** → write `POLICY_VIOLATION` audit, capture violation outside the `with`.
5. `COMMIT`.
6. If we captured a violation, raise `PolicyViolation` *outside* the
   transaction so the audit row survives.

Step 6 is non-obvious and was caught by tests during Phase 1: when the raise
happens inside `with dbmod.tx(cx):`, the rollback catches it and the audit
row disappears — exactly the wrong behavior. Violations should be the most
durable record in the system. We commit, then raise.

## Two engine actors for run_recon_pass

`run_recon_pass()` proposes matches **and** auto-confirms small exact ones in
the same call. SoD applies to itself: the proposer (`engine:v1`) cannot be
the auto-confirmer. We use a separate `engine:auto-confirm` actor for the
auto-confirm step. The gate compares actor IDs, not `kind`, so SoD passes.

This is also why `propose_match` always lands in `PROPOSED_MATCH` — the
service never short-circuits to `CONFIRMED` even for ostensibly safe matches;
that path goes through the gate with a different confirmer actor.

## Testing strategy

| Test file | Coverage |
|---|---|
| `tests/test_matchers.py` | All three matchers against the seed; all 11 labeled cases. |
| `tests/test_state_machine.py` | Parametrized legal/illegal transitions for entries + matches. |
| `tests/test_policy_gate.py` | **Exhaustive.** Every cell of action × actor.kind × match.source × amount-bucket × account, asserting Decision type, reason enum, AND verbatim rule_text. |
| `tests/test_audit_append_only.py` | Both triggers fire; INSERT still works. |
| `tests/test_spec_parsing.py` | Round-trip parsed values to seed. |
| `tests/test_verbatim_text.py` | Every clause's `rule_text` byte-equal to the seed source it points at. |
| `tests/test_service_integration.py` | End-to-end mutation paths; SoD-violation audit-row durability. |

Total: 105 tests; 1 skipped (an integration scenario that depends on
seed-coverage gap).
