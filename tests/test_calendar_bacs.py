"""closegate_policy.calendar — UK_BACS adapter tests.

The UK BACS calendar tracks UK bank-business days. closegate adapts the
``holidays`` library's ``GB`` country list, which covers the headline
public holidays the bank network closes on. State-level or
Scotland/Northern-Ireland-specific closures are not in scope here —
adopters that need that fidelity register a subdiv-specific adapter.

These tests pin the headline dates so a library upgrade can't silently
shift business-day arithmetic across version boundaries.
"""

from __future__ import annotations

from datetime import date

import pytest
from closegate_policy.calendar import (
    Calendar,
    business_days_between,
    for_calendar,
    is_business_day,
    next_business_day,
)


@pytest.fixture(scope="module")
def adapter():
    return for_calendar(Calendar.UK_BACS)


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 1),  # New Year's Day
        date(2025, 4, 18),  # Good Friday
        date(2025, 12, 25),  # Christmas Day
        date(2025, 12, 26),  # Boxing Day
    ],
)
def test_uk_bank_holidays_are_holidays(adapter, d: date):
    assert adapter.is_holiday(d) is True
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 25),  # Saturday
        date(2025, 1, 26),  # Sunday
        date(2025, 6, 7),  # Saturday
        date(2025, 6, 8),  # Sunday
    ],
)
def test_weekends_are_not_business_days(adapter, d: date):
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 6, 4),  # Wednesday, no holiday
        date(2025, 10, 1),  # Wednesday, no holiday
    ],
)
def test_ordinary_weekdays_are_business_days(adapter, d: date):
    assert adapter.is_business_day(d) is True


def test_next_business_day_skips_christmas_weekend():
    """2025-12-25 Thu (Christmas) and 26 Fri (Boxing) + weekend ⇒ next is Mon 29."""
    assert next_business_day(date(2025, 12, 24), Calendar.UK_BACS) == date(2025, 12, 29)


def test_business_days_between_excludes_holidays():
    # Mon 23 Dec → Mon 29 Dec (exclusive start, inclusive end).
    # Tue 24 (biz), Thu 25 (X), Fri 26 (Box), Sat-Sun, Mon 29 (biz) = 2 business days.
    n = business_days_between(date(2025, 12, 23), date(2025, 12, 29), Calendar.UK_BACS)
    assert n == 2


def test_is_business_day_helper_matches_adapter(adapter):
    d = date(2025, 6, 4)
    assert is_business_day(d, Calendar.UK_BACS) == adapter.is_business_day(d)
