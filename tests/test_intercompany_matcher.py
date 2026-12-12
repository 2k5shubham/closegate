"""closegate_engine.engine.matchers.intercompany — IC matcher tests (M7 D)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from closegate_engine.domain.models import Entry, EntrySide, EntryState
from closegate_engine.engine.matchers.intercompany import (
    AccountCodePairMatcher,
    IntercompanyMatcher,
    JsonRulesMatcher,
    NoOpMatcher,
    configure_json_rules,
    get_ic_matcher,
    register_ic_matcher,
)

# --- Test helpers -----------------------------------------------------------


def _entry(
    *,
    entry_id: str,
    account_code: str,
    amount: str,
    entity_id: str | None = None,
    currency: str = "USD",
    side: EntrySide = EntrySide.GL,
) -> Entry:
    """Build an Entry with the entity_id encoded in `reference` per closegate convention."""
    return Entry(
        entry_id=entry_id,
        side=side,
        account_code=account_code,
        account_name=f"Account {account_code}",
        amount=Decimal(amount),
        currency=currency,
        counterparty="counterparty",
        reference=f"{entity_id}::ref-{entry_id}" if entity_id else f"ref-{entry_id}",
        ts=datetime(2026, 5, 22, tzinfo=UTC),
        state=EntryState.UNMATCHED,
    )


def _entities(*ids: str) -> list[dict]:
    return [
        {
            "entity_id": i,
            "timezone": "America/New_York",
            "cutoff_time": "23:59",
            "calendar": "US_FEDERAL",
        }
        for i in ids
    ]


# --- Protocol conformance ---------------------------------------------------


def test_all_implementations_satisfy_protocol():
    assert isinstance(NoOpMatcher(), IntercompanyMatcher)
    assert isinstance(AccountCodePairMatcher(), IntercompanyMatcher)
    assert isinstance(JsonRulesMatcher(), IntercompanyMatcher)


# --- NoOpMatcher ------------------------------------------------------------


def test_noop_returns_empty():
    m = NoOpMatcher()
    entries = [_entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="us")]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert pairs == []


# --- AccountCodePairMatcher -------------------------------------------------


def test_account_code_matcher_pairs_1500_with_2500():
    """1500-uk on US ↔ 2500-us on UK at the same amount."""
    m = AccountCodePairMatcher()
    entries = [
        _entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="us"),
        _entry(entry_id="B", account_code="2500-us", amount="1000", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert len(pairs) == 1
    p = pairs[0]
    assert p.from_entity_id == "us"
    assert p.to_entity_id == "uk"
    assert p.from_entry_id == "A"
    assert p.to_entry_id == "B"
    assert p.amount == Decimal("1000")
    assert p.amount_diff == Decimal("0")


def test_account_code_matcher_ignores_unrelated_entries():
    m = AccountCodePairMatcher()
    entries = [
        _entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="us"),
        _entry(entry_id="B", account_code="2500-us", amount="1000", entity_id="uk"),
        # Regular GL/SL entries, no IC prefix
        _entry(entry_id="C", account_code="1110", amount="500", entity_id="us"),
        _entry(entry_id="D", account_code="4010", amount="2000", entity_id="us"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert len(pairs) == 1


def test_account_code_matcher_three_entity_holdco():
    """Multiple entity pairs in one run; all 3 pairs surface."""
    m = AccountCodePairMatcher()
    entries = [
        # US ↔ UK
        _entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="us"),
        _entry(entry_id="B", account_code="2500-us", amount="1000", entity_id="uk"),
        # US ↔ DE
        _entry(entry_id="C", account_code="1500-de", amount="2500", entity_id="us"),
        _entry(entry_id="D", account_code="2500-us", amount="2500", entity_id="de"),
        # UK ↔ DE
        _entry(entry_id="E", account_code="1500-de", amount="750", entity_id="uk"),
        _entry(entry_id="F", account_code="2500-uk", amount="750", entity_id="de"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk", "de"))
    assert len(pairs) == 3
    # Ordering is by (from_entity_id, from_entry_id) for determinism.
    assert pairs[0].from_entity_id == "uk" and pairs[0].to_entity_id == "de"
    # us pair where from_entry_id="A" (uk) sorts before "C" (de).
    assert pairs[1].from_entity_id == "us" and pairs[1].to_entity_id == "uk"
    assert pairs[2].from_entity_id == "us" and pairs[2].to_entity_id == "de"


def test_account_code_matcher_unmatched_amount_stays_unmatched():
    """Receivable on US, no matching payable on UK → no pair."""
    m = AccountCodePairMatcher()
    entries = [
        _entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="us"),
        _entry(entry_id="B", account_code="2500-us", amount="9999", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert pairs == []


def test_account_code_matcher_unknown_entity_ignored():
    """Entry whose entity_id isn't in the registry is skipped."""
    m = AccountCodePairMatcher()
    entries = [
        _entry(entry_id="A", account_code="1500-uk", amount="1000", entity_id="other"),
        _entry(entry_id="B", account_code="2500-other", amount="1000", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))  # 'other' not in entities
    assert pairs == []


def test_account_code_matcher_custom_prefixes():
    """Adopters override the prefixes for non-standard COAs."""
    m = AccountCodePairMatcher(receivable_prefix="2100", payable_prefix="3100")
    entries = [
        _entry(entry_id="A", account_code="2100-uk", amount="1000", entity_id="us"),
        _entry(entry_id="B", account_code="3100-us", amount="1000", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert len(pairs) == 1


# --- JsonRulesMatcher -------------------------------------------------------


def test_json_rules_empty_returns_empty():
    m = JsonRulesMatcher(rules=[])
    pairs = m.find_pairs(
        [_entry(entry_id="A", account_code="1500", amount="1000")], _entities("us")
    )
    assert pairs == []


def test_json_rules_matches_declared_pair():
    rules = [
        {
            "name": "JP-IN services",
            "from_entity": "jp-parent",
            "from_account": "1510",
            "to_entity": "in-sub",
            "to_account": "3050",
            "currency_pair": "JPY:INR",
        }
    ]
    m = JsonRulesMatcher(rules=rules)
    entries = [
        _entry(
            entry_id="A",
            account_code="1510",
            amount="100000",
            entity_id="jp-parent",
            currency="JPY",
        ),
        _entry(
            entry_id="B", account_code="3050", amount="100000", entity_id="in-sub", currency="INR"
        ),
    ]
    pairs = m.find_pairs(entries, _entities("jp-parent", "in-sub"))
    assert len(pairs) == 1
    p = pairs[0]
    assert p.from_entry_id == "A"
    assert p.to_entry_id == "B"
    assert p.rule_name == "JP-IN services"
    assert p.currency_pair == "JPY:INR"


def test_json_rules_consumes_each_pair_once():
    """One rule pairs three sources with three matching destinations."""
    rules = [
        {
            "from_entity": "us",
            "from_account": "1500",
            "to_entity": "uk",
            "to_account": "2500",
        }
    ]
    m = JsonRulesMatcher(rules=rules)
    entries = [
        _entry(entry_id="A", account_code="1500", amount="100", entity_id="us"),
        _entry(entry_id="B", account_code="1500", amount="200", entity_id="us"),
        _entry(entry_id="C", account_code="2500", amount="100", entity_id="uk"),
        _entry(entry_id="D", account_code="2500", amount="200", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert len(pairs) == 2
    # Each destination consumed exactly once
    to_ids = {p.to_entry_id for p in pairs}
    assert to_ids == {"C", "D"}


def test_json_rules_skips_malformed_rule():
    """Missing fields → log + skip; doesn't crash."""
    rules = [
        {
            "name": "ok",
            "from_entity": "us",
            "from_account": "1500",
            "to_entity": "uk",
            "to_account": "2500",
        },
        {"name": "missing fields"},  # invalid
    ]
    m = JsonRulesMatcher(rules=rules)
    entries = [
        _entry(entry_id="A", account_code="1500", amount="100", entity_id="us"),
        _entry(entry_id="B", account_code="2500", amount="100", entity_id="uk"),
    ]
    pairs = m.find_pairs(entries, _entities("us", "uk"))
    assert len(pairs) == 1


# --- Registry --------------------------------------------------------------


def test_default_ic_matcher_is_noop(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_IC_MATCHER", raising=False)
    m = get_ic_matcher()
    assert m.name == "none"


def test_env_selects_ic_matcher(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_IC_MATCHER", "account_code_pair")
    m = get_ic_matcher()
    assert m.name == "account_code_pair"


def test_configure_json_rules_registers():
    rules = [
        {
            "name": "test",
            "from_entity": "us",
            "from_account": "1500",
            "to_entity": "uk",
            "to_account": "2500",
        }
    ]
    matcher = configure_json_rules(rules)
    assert matcher.rules == rules
    resolved = get_ic_matcher("json_rules")
    assert resolved is matcher


def test_register_custom_ic_matcher():
    """Adopter pattern: subclass + register."""

    class MyMatcher:
        name = "ml_based"

        def find_pairs(self, entries, entities):
            return []

    register_ic_matcher("ml_based", MyMatcher())
    m = get_ic_matcher("ml_based")
    assert m.name == "ml_based"


def test_get_unknown_ic_matcher_raises():
    with pytest.raises(KeyError, match="Unknown IC matcher"):
        get_ic_matcher("nonexistent")
