---
title: Reference — intercompany matcher adapters
description: Protocol contract for `IntercompanyMatcher` plus the three shipped implementations (NoOpMatcher, AccountCodePairMatcher, JsonRulesMatcher).
---

# Reference — intercompany matcher adapters

Wire-level reference. For the architecture rationale see
[Concepts — intercompany matching](../concepts/intercompany-matching.md).

## The Protocol

```python
class IntercompanyMatcher(Protocol):
    name: str

    def find_pairs(
        self,
        entries: list[Entry],
        entities: list[dict[str, Any]],
    ) -> list[IntercompanyMatch]: ...
```

`IntercompanyMatch` carries:

- `from_entity_id`, `to_entity_id` — the entities on either side
- `from_entry_id`, `to_entry_id` — the matched entry IDs
- `amount` — the canonical amount (absolute value)
- `currency_pair` — e.g. `"USD:GBP"`
- `amount_diff` — optional; non-zero when amounts disagree within tolerance
- `rule_name` — for JsonRulesMatcher; empty for AccountCodePairMatcher

Selection at runtime: `CLOSEGATE_IC_MATCHER` env var. Default: `none`.

## `NoOpMatcher` (default)

Returns `[]`. Preserves the pre-M7 manual T2-HITL workaround (IC
accounts tagged `tier_override=T2` so every IC transaction hits HITL).

## `AccountCodePairMatcher`

Convention-based. Pairs `1500-<X>` on entity `X` ↔ `2500-<X>` on the
opposing entity (the suffix names the opposing entity).

Override the COA prefixes:

```python
AccountCodePairMatcher(
    receivable_prefix="2100",  # custom IC receivable
    payable_prefix="3100",     # custom IC payable
)
```

## `JsonRulesMatcher`

Declarative rules block in `policy.yaml`:

```yaml
intercompany_rules:
  - name: "JP-parent → IN-sub services"
    from_entity: jp-parent
    from_account: "1510"
    to_entity: in-sub
    to_account: "3050"
    currency_pair: "JPY:INR"
```

Each rule fires independently. Each destination entry is consumed by
at most one rule (stable iteration order = determinism).

## Source

[`closegate_engine.engine.matchers.intercompany`](https://github.com/esploro-group/closegate/blob/main/packages/closegate_engine/src/closegate_engine/engine/matchers/intercompany.py).
Tests: [`tests/test_intercompany_matcher.py`](https://github.com/esploro-group/closegate/blob/main/tests/test_intercompany_matcher.py).

## Entity resolution

The matcher resolves an entry's owning entity by parsing the `reference`
field (`<entity_id>::<original_ref>`). Adopters with a different
convention subclass + override `_owning_entity_id()`.

## Writing your own

```python
from closegate_engine.engine.matchers.intercompany import (
    register_ic_matcher, IntercompanyMatch,
)

class MlPairFinder:
    name = "ml_based"
    def find_pairs(self, entries, entities):
        ... # return list[IntercompanyMatch]

register_ic_matcher("ml_based", MlPairFinder())
# Then CLOSEGATE_IC_MATCHER=ml_based selects it.
```

The audit trail records the matcher name so the auditor can identify
which IC pairs came from a deterministic rule vs an ML inference.
