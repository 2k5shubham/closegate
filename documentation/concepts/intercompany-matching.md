---
title: Intercompany matching — closegate's pluggable IC pair-finder
description: How closegate pairs intercompany entries across entities via a Protocol + registry. Default no-op preserves manual workflow; account-code-pair + JSON-rules adapters automate.
---

# Intercompany matching

<div class="answer-box" markdown>
**closegate ships an extensible intercompany matcher** that runs as the
first pass in reconciliation, pairing IC receivables (typically `1500-X`
on entity A's books) with IC payables (`2500-X` on entity B's). Default
is `NoOpMatcher` — preserves the M0–M6 manual T2-HITL pattern. Switch
to `AccountCodePairMatcher` (convention-based) or `JsonRulesMatcher`
(declarative `policy.yaml` rules) once your multi-entity data lands.
Adopters extend the `IntercompanyMatcher` Protocol for ML-based
pair-finders or proprietary mappings.
</div>

## Why a dedicated matcher

Multi-jurisdiction holdcos have a recurring pattern: an entry in entity
A's books pairs with an opposing entry in entity B's. Without first-class
support, closegate's M0–M6 workaround was tagging IC accounts with
`account_sensitivity: tier_override=T2` so every IC transaction hit HITL.
That works but burns controller time on routine pairs that follow a
deterministic convention.

The IC matcher closes that gap. Pre-paired IC entries get a regular
`Match` row at `match_type=intercompany`; the regular GL ↔ SL matcher
sees them as already-matched and doesn't double-claim. T2 review is
still required (intercompany is SOX-significant), but the controller is
reviewing a *pair*, not searching for one.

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

`IntercompanyMatch` carries from-entity, to-entity, both entry IDs,
amount, currency pair, optional amount diff, and the rule name (for
JSON-rules-based matches — empty for convention-based).

## Shipped implementations

### `NoOpMatcher` — default

Returns an empty list. Preserves the pre-M7 behaviour. Adopters keep
their IC accounts tagged `tier_override=T2` for manual HITL pairing
until they're ready to automate.

### `AccountCodePairMatcher` — convention-based

The most common COA pattern. Pairs:

- `1500-uk` on entity `us` (IC receivable from UK) ↔
- `2500-us` on entity `uk` (IC payable to US)

at the same absolute amount. The suffix on the account code names the
*opposing* entity — what's owed *to* whom and *by* whom is encoded in
the code itself.

Adopters whose COA uses different prefixes override:

```python
AccountCodePairMatcher(
    receivable_prefix="2100",   # custom IC receivable code
    payable_prefix="3100",      # custom IC payable code
)
```

### `JsonRulesMatcher` — declarative

For asymmetric or non-conventional COAs, declare pairings explicitly
in `policy.yaml`:

```yaml
intercompany_rules:
  - name: "JP-parent → IN-sub services"
    from_entity: jp-parent
    from_account: "1510"
    to_entity: in-sub
    to_account: "3050"
    currency_pair: "JPY:INR"
  - name: "US-parent → DE-sub goods"
    from_entity: us-parent
    from_account: "1500"
    to_entity: de-sub
    to_account: "2500"
```

Each rule fires independently; multiple rules can target overlapping
accounts. Each destination entry is consumed by at most one rule
(stable iteration order ensures determinism).

## How entities are identified

closegate's `Entry` model doesn't carry an explicit `entity_id` field
today. The convention is: the owning entity is encoded in the
`reference` field as `<entity_id>::<original-ref>` (double-colon
separator). The matcher's `_owning_entity_id()` helper parses this.

Adopters with a different convention subclass the matcher + override
the resolver:

```python
class MyMatcher(AccountCodePairMatcher):
    def _owning_entity_id(self, entry, known):
        return entry.account_name.split(":", 1)[0]
```

## Adopter extension — ML-based pair finding

The Protocol is open. Plug in anything that takes entries + entities
and returns IC pairs:

```python
from closegate_engine.engine.matchers.intercompany import (
    IntercompanyMatch, register_ic_matcher,
)

class MlPairFinder:
    name = "ml_based"

    def __init__(self, model_path: str):
        self.model = load_model(model_path)

    def find_pairs(self, entries, entities):
        # Bring your own embedding + clustering / siamese network / whatever
        candidates = self.model.predict(entries)
        return [IntercompanyMatch(...) for c in candidates if c.confidence > 0.9]

register_ic_matcher("ml_based", MlPairFinder("path/to/model.pt"))
```

Then `CLOSEGATE_IC_MATCHER=ml_based` selects it. The Protocol contract
holds; the audit log records `match_type=intercompany` either way.

## SoD + tier routing

Every IC match defaults to **tier T2**. The audit log records the
matcher name (e.g. `account_code_pair`) so the auditor can identify
which IC pairs came from a deterministic rule vs an ML inference.
Per-entity policy override (M7 A.7) lets adopters lower this to T1
for known-safe rule patterns; raising to T3 (dual-HITL) is appropriate
for any pair above the entity's materiality threshold.

## Error handling

- Unknown entity in the registry → entry skipped silently (the entity
  isn't part of this close).
- Same entity on both sides → entry skipped (can't be IC).
- Amount mismatch beyond `tolerance` → no pair returned; entries fall
  through to the regular matcher.
- Malformed rule in `JsonRulesMatcher` → logged + skipped; other rules
  continue.

## Related

- [FX rates](fx-rates.md) — companion M7 adapter; rate adapters convert
  cross-currency IC amounts before pair comparison
- [Multi-tz close overlap](multi-tz-close-overlap.md) — IC pairs across
  entities with different cutoffs surface in the overlap window banner
- [What we automate](what-we-automate.md) — tier routing T0/T1/T2/T3
- [Reference — IC adapters](../reference/intercompany-adapters.md)
- Source: [`closegate_engine.engine.matchers.intercompany`](https://github.com/esploro-group/closegate/blob/main/packages/closegate_engine/src/closegate_engine/engine/matchers/intercompany.py)
