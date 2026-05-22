"""Intercompany matcher Protocol + reference implementations (M7 D).

Multi-jurisdiction holdcos have a recurring pattern: an entry in
entity A's books (typically an IC receivable, account 1500-X) pairs
with an opposing entry in entity B's books (typically an IC payable,
account 2500-X) for the same amount. Pre-M7 closegate had no
first-class IC matcher — the workaround was to tag IC accounts with
``account_sensitivity: tier_override=T2`` so every IC transaction
hit HITL.

The IC matcher closes that gap. It runs as a **first pass** in the
reconciliation pipeline, before the regular matcher; IC-matched pairs
are removed from the unmatched pool so the regular GL ↔ SL matcher
doesn't double-claim them.

Three implementations ship:

- :class:`NoOpMatcher` (default) — returns an empty list. Preserves
  the pre-M7 behaviour where adopters routed IC manually via T2 HITL.
- :class:`AccountCodePairMatcher` — convention-based: pairs ``1500-X``
  in entity X with ``2500-X`` (or just ``2500``) in the opposing
  entity. The most common COA pattern in real holdcos.
- :class:`JsonRulesMatcher` — declarative rules from ``policy.yaml``'s
  ``intercompany_rules:`` block. Use when the COA doesn't follow the
  1500/2500 convention or the entity-account mapping is asymmetric.

Adopters extend by subclassing :class:`IntercompanyMatcher` for
patterns we don't ship out of the box.

Configurable via the ``CLOSEGATE_IC_MATCHER`` env var (default
``none`` — adopters opt in once they have multi-entity data).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol, runtime_checkable

from closegate_engine.domain.models import Entry, MatchType

logger = logging.getLogger("closegate_engine.engine.matchers.intercompany")


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IntercompanyMatch:
    """One pair of opposing intercompany entries.

    Persisted as a regular ``Match`` row at ``match_type=intercompany``
    + ``MatchSource.ENGINE``. The two ``entry_id`` references are
    canonical: `from_entry_id` is the IC receivable (e.g. on the
    selling entity's books), `to_entry_id` is the IC payable on the
    buying entity's books.

    ``amount_diff`` carries the (signed) Decimal difference between
    the two entries' base-currency-converted amounts. Zero means an
    exact match; non-zero values surface as variance for HITL review.
    """

    from_entity_id: str
    to_entity_id: str
    from_entry_id: str
    to_entry_id: str
    amount: Decimal
    currency_pair: str          # e.g. "USD:JPY" or "USD:USD"
    amount_diff: Decimal = Decimal("0")
    rule_name: str | None = None  # which JsonRulesMatcher rule fired, if applicable


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class IntercompanyMatcher(Protocol):
    """The IC matcher Protocol every implementation conforms to.

    Stateless. Operates on the full pool of unmatched entries across
    entities + the entity registry. Returns IC pairs; the pipeline
    removes the paired entries from the unmatched pool before the
    regular matcher runs.

    Implementations MUST be deterministic — given the same entries +
    entities, the same pairs come back. The matching priority within
    an implementation is up to the implementation, but ties should
    break on ``entry_id`` for reproducibility.
    """

    name: str

    def find_pairs(
        self,
        entries: list[Entry],
        entities: list[dict[str, Any]],
    ) -> list[IntercompanyMatch]: ...


# ---------------------------------------------------------------------------
# Implementations
# ---------------------------------------------------------------------------


@dataclass
class NoOpMatcher:
    """Default — returns an empty list. Preserves pre-M7 behaviour.

    Adopters who want IC matching set ``CLOSEGATE_IC_MATCHER`` to
    ``account_code_pair`` or ``json_rules``. Until then, IC accounts
    can stay tagged ``account_sensitivity: tier_override=T2`` for
    manual HITL pairing.
    """

    name: str = "none"

    def find_pairs(
        self,
        entries: list[Entry],
        entities: list[dict[str, Any]],
    ) -> list[IntercompanyMatch]:
        return []


# Constants for the account-code convention. Both can be overridden
# via constructor args for adopters with different chart-of-accounts.
DEFAULT_IC_RECEIVABLE_PREFIX = "1500"
DEFAULT_IC_PAYABLE_PREFIX = "2500"


@dataclass
class AccountCodePairMatcher:
    """Convention-based matcher: 1500-X (IC receivable) ↔ 2500-X (IC payable).

    The X suffix names the opposing entity. So ``1500-uk-sub`` on the
    US parent's books pairs with ``2500-us-parent`` on the UK sub's
    books, both for the same amount.

    Adopters whose COA varies override the two prefix constants:

    .. code-block:: python

        AccountCodePairMatcher(
            receivable_prefix="2100",  # custom IC receivable code
            payable_prefix="3100",     # custom IC payable code
        )

    The pair is considered a match when:

    1. Both entries' account codes start with the configured prefixes
    2. Both entries belong to entities listed in the registry
    3. The account suffix on each side names the opposing entity
    4. Amounts agree within ``tolerance`` (default $0 — exact pair)
    """

    name: str = "account_code_pair"
    receivable_prefix: str = DEFAULT_IC_RECEIVABLE_PREFIX
    payable_prefix: str = DEFAULT_IC_PAYABLE_PREFIX
    tolerance: Decimal = Decimal("0")

    def find_pairs(
        self,
        entries: list[Entry],
        entities: list[dict[str, Any]],
    ) -> list[IntercompanyMatch]:
        entity_ids = {e.get("entity_id") for e in entities if e.get("entity_id")}
        if not entity_ids:
            return []

        # Partition entries by (prefix, owning_entity, opposing_entity).
        # An IC receivable on US-parent for the UK sub has:
        #   account_code = "1500-uk-sub", entity = "us-parent"
        # An IC payable on UK-sub for the US parent has:
        #   account_code = "2500-us-parent", entity = "uk-sub"
        # We pair on (amount, swap of owning/opposing).
        receivables: dict[tuple[str, str, Decimal], Entry] = {}
        payables: dict[tuple[str, str, Decimal], Entry] = {}

        for entry in entries:
            owning = _owning_entity_id(entry, entity_ids)
            if not owning:
                continue
            code = entry.account_code
            for prefix, bucket in (
                (self.receivable_prefix, receivables),
                (self.payable_prefix, payables),
            ):
                if not code.startswith(prefix):
                    continue
                opposing = _opposing_entity_from_suffix(code, prefix, entity_ids)
                if opposing is None or opposing == owning:
                    continue
                key = (owning, opposing, entry.amount.copy_abs())
                # Tie-break on entry_id for determinism.
                if key not in bucket or entry.entry_id < bucket[key].entry_id:
                    bucket[key] = entry

        # For every receivable, look for the mirror payable: same amount,
        # owning + opposing swapped.
        pairs: list[IntercompanyMatch] = []
        for (rec_owner, rec_opposing, rec_amount), rec in receivables.items():
            payable_key = (rec_opposing, rec_owner, rec_amount)
            if payable_key not in payables:
                continue
            pay = payables[payable_key]
            diff = (rec.amount.copy_abs() - pay.amount.copy_abs()).copy_abs()
            if diff > self.tolerance:
                continue
            pairs.append(
                IntercompanyMatch(
                    from_entity_id=rec_owner,
                    to_entity_id=rec_opposing,
                    from_entry_id=rec.entry_id,
                    to_entry_id=pay.entry_id,
                    amount=rec.amount.copy_abs(),
                    currency_pair=f"{rec.currency}:{pay.currency}",
                    amount_diff=diff,
                    rule_name=None,
                )
            )

        # Stable ordering for reproducible audit logs.
        pairs.sort(key=lambda p: (p.from_entity_id, p.from_entry_id))
        return pairs


def _owning_entity_id(entry: Entry, known: set[str]) -> str | None:
    """Resolve the entry's owning entity_id from its counterparty/reference.

    closegate's ``Entry`` model doesn't carry an explicit ``entity_id``
    field today — the convention is that the entity owns the entry by
    virtue of which database it lives in. For multi-entity recon we
    encode the owning entity into the ``reference`` field as
    ``<entity_id>::<original-ref>``. Adopters with a different
    convention override this resolver.
    """
    ref = entry.reference or ""
    if "::" in ref:
        candidate = ref.split("::", 1)[0]
        if candidate in known:
            return candidate
    return None


def _opposing_entity_from_suffix(
    account_code: str, prefix: str, known: set[str],
) -> str | None:
    """Extract the opposing entity_id from an IC account code suffix.

    `1500-uk-sub` → `uk-sub`; falls back to None if the suffix doesn't
    name a known entity.
    """
    if not account_code.startswith(prefix):
        return None
    suffix = account_code[len(prefix):].lstrip("-_.:/")
    if not suffix:
        return None
    if suffix in known:
        return suffix
    return None


@dataclass
class JsonRulesMatcher:
    """Declarative IC rules from policy.yaml's ``intercompany_rules:``.

    Each rule names: from-entity, from-account, to-entity, to-account,
    optional currency_pair. The matcher walks unmatched entries and
    pairs strictly on the configured tuples — useful when:

    - Your COA doesn't follow the 1500/2500 convention
    - IC mapping is asymmetric (e.g. JP parent uses 1510; IN sub uses 3050)
    - You want explicit per-rule audit traceability

    Sample policy.yaml block:

    .. code-block:: yaml

        intercompany_rules:
          - name: "JP-parent → IN-sub services"
            from_entity: jp-parent
            from_account: "1510"
            to_entity: in-sub
            to_account: "3050"
            currency_pair: "JPY:INR"
    """

    name: str = "json_rules"
    rules: list[dict[str, Any]] = field(default_factory=list)
    tolerance: Decimal = Decimal("0")

    @classmethod
    def from_policy(cls, intercompany_rules: list[dict[str, Any]] | None) -> "JsonRulesMatcher":
        return cls(rules=list(intercompany_rules or []))

    def find_pairs(
        self,
        entries: list[Entry],
        entities: list[dict[str, Any]],
    ) -> list[IntercompanyMatch]:
        if not self.rules:
            return []
        known = {e.get("entity_id") for e in entities if e.get("entity_id")}

        # Index entries by (entity, account). Use canonical key.
        index: dict[tuple[str, str], list[Entry]] = {}
        for entry in entries:
            owning = _owning_entity_id(entry, known)
            if not owning:
                continue
            index.setdefault((owning, entry.account_code), []).append(entry)

        pairs: list[IntercompanyMatch] = []
        for rule in self.rules:
            from_entity = rule.get("from_entity")
            from_account = rule.get("from_account")
            to_entity = rule.get("to_entity")
            to_account = rule.get("to_account")
            rule_name = rule.get("name") or f"{from_account}→{to_account}"
            if not (from_entity and from_account and to_entity and to_account):
                logger.warning(
                    "intercompany rule %s is missing required fields; skipping",
                    rule_name,
                )
                continue

            from_entries = sorted(
                index.get((from_entity, from_account), []),
                key=lambda e: e.entry_id,
            )
            to_entries = sorted(
                index.get((to_entity, to_account), []),
                key=lambda e: e.entry_id,
            )
            # Pair on amount with stable order; consume each entry once.
            consumed_to: set[str] = set()
            for src in from_entries:
                match: Entry | None = None
                for dst in to_entries:
                    if dst.entry_id in consumed_to:
                        continue
                    if abs(src.amount.copy_abs() - dst.amount.copy_abs()) > self.tolerance:
                        continue
                    match = dst
                    break
                if match is None:
                    continue
                consumed_to.add(match.entry_id)
                pairs.append(
                    IntercompanyMatch(
                        from_entity_id=from_entity,
                        to_entity_id=to_entity,
                        from_entry_id=src.entry_id,
                        to_entry_id=match.entry_id,
                        amount=src.amount.copy_abs(),
                        currency_pair=(
                            rule.get("currency_pair")
                            or f"{src.currency}:{match.currency}"
                        ),
                        amount_diff=Decimal("0"),
                        rule_name=rule_name,
                    )
                )

        pairs.sort(key=lambda p: (p.from_entity_id, p.from_entry_id))
        return pairs


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


_REGISTRY: dict[str, IntercompanyMatcher] = {
    "none": NoOpMatcher(),
    "account_code_pair": AccountCodePairMatcher(),
    "json_rules": JsonRulesMatcher(),  # empty rules → empty result
}


def register_ic_matcher(name: str, matcher: IntercompanyMatcher) -> None:
    """Register a custom IC matcher (proprietary mapping, ML-based pair-finder, etc.)."""
    _REGISTRY[name] = matcher


def get_ic_matcher(name: str | None = None) -> IntercompanyMatcher:
    """Resolve an IC matcher by name.

    If ``name`` is None, reads ``CLOSEGATE_IC_MATCHER`` from the
    environment, defaulting to ``none`` (the pre-M7 behaviour).
    """
    resolved = name or os.environ.get("CLOSEGATE_IC_MATCHER", "none")
    if resolved not in _REGISTRY:
        raise KeyError(
            f"Unknown IC matcher {resolved!r}. "
            f"Registered: {sorted(_REGISTRY)}. "
            f"Adopters subclass + register via register_ic_matcher()."
        )
    return _REGISTRY[resolved]


def configure_json_rules(intercompany_rules: list[dict[str, Any]] | None) -> JsonRulesMatcher:
    """Convenience: build + register a JsonRulesMatcher from policy.yaml.

    Engine startup calls this after parsing policy.yaml's
    ``intercompany_rules:`` block. Subsequent
    ``get_ic_matcher("json_rules")`` calls return the now-populated matcher.
    """
    matcher = JsonRulesMatcher.from_policy(intercompany_rules)
    register_ic_matcher("json_rules", matcher)
    return matcher
