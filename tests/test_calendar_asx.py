"""closegate_policy.calendar — AU_ASX adapter tests (M7 C.2)."""

from __future__ import annotations

from datetime import date

import pytest
from closegate_policy.calendar import (
    Calendar,
    business_days_between,
    for_calendar,
    is_business_day,
)


@pytest.fixture(scope="module")
def adapter():
    return for_calendar(Calendar.AU_ASX)


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 1),  # New Year's Day
        date(2025, 1, 27),  # Australia Day (observed; Jan 26 falls Sun)
        date(2025, 4, 18),  # Good Friday
        date(2025, 4, 25),  # ANZAC Day
        date(2025, 6, 9),  # King's Birthday (2nd Mon June, AU national)
        date(2025, 12, 25),  # Christmas Day
        date(2025, 12, 26),  # Boxing Day
    ],
)
def test_au_national_holidays_are_holidays(adapter, d: date):
    assert adapter.is_holiday(d) is True
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 25),  # Saturday
        date(2025, 1, 26),  # Sunday (Australia Day this year)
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


def test_business_days_between_excludes_anzac_day():
    # Thu Apr 24 → Mon Apr 28: Fri Apr 25 closed (ANZAC), Sat-Sun, Mon Apr 28.
    # Exclusive start / inclusive end ⇒ 1 business day (just Mon).
    n = business_days_between(date(2025, 4, 24), date(2025, 4, 28), Calendar.AU_ASX)
    assert n == 1


def test_is_business_day_helper_matches_adapter(adapter):
    d = date(2025, 6, 4)
    assert is_business_day(d, Calendar.AU_ASX) == adapter.is_business_day(d)
