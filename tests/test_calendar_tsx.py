"""closegate_policy.calendar — CA_TSX adapter tests (M7 C.2)."""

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
    return for_calendar(Calendar.CA_TSX)


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 1),  # New Year's Day
        date(2025, 2, 17),  # Family Day (3rd Mon Feb)
        date(2025, 5, 19),  # Victoria Day (Mon before May 25)
        date(2025, 7, 1),  # Canada Day
        date(2025, 9, 1),  # Labour Day (1st Mon Sept)
        date(2025, 10, 13),  # Thanksgiving (2nd Mon Oct)
        date(2025, 12, 25),  # Christmas
        date(2025, 12, 26),  # Boxing Day
    ],
)
def test_ca_national_holidays_are_holidays(adapter, d: date):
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
        date(2025, 11, 11),  # Remembrance Day — observed in CA but TSX stays open
    ],
)
def test_ordinary_weekdays_are_business_days(adapter, d: date):
    assert adapter.is_business_day(d) is True


def test_business_days_between_excludes_canada_day():
    # Mon Jun 30 → Mon Jul 7: Tue Jul 1 (Canada Day) closed, Sat-Sun closed.
    # Exclusive start / inclusive end ⇒ Wed Jul 2, Thu, Fri, Mon = 4 biz days.
    n = business_days_between(date(2025, 6, 30), date(2025, 7, 7), Calendar.CA_TSX)
    assert n == 4


def test_is_business_day_helper_matches_adapter(adapter):
    d = date(2025, 6, 4)
    assert is_business_day(d, Calendar.CA_TSX) == adapter.is_business_day(d)
