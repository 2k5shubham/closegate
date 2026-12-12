"""closegate_policy.calendar — IN_NSE adapter tests.

National Stock Exchange of India trading days via
``pandas_market_calendars``. The exchange closes for India's national
holidays (Republic Day, Independence Day, Gandhi Jayanti), the major
religious holidays (Diwali, Holi, Eid, Christmas), and weekends.

NSE publishes a fresh trading-day list each November for the following
calendar year; these tests pin headline dates only. Adopters whose
operations span a state-specific holiday (e.g. Maharashtra Day) should
register a custom adapter via ``register_calendar``.
"""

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
    return for_calendar(Calendar.IN_NSE)


@pytest.mark.parametrize(
    "d",
    [
        date(2024, 1, 26),  # Republic Day (Friday, unambiguous market close)
        date(2025, 4, 18),  # Good Friday
        date(2025, 8, 15),  # Independence Day
        date(2025, 10, 2),  # Gandhi Jayanti
        date(2025, 12, 25),  # Christmas Day
    ],
)
def test_in_national_holidays_are_holidays(adapter, d: date):
    assert adapter.is_holiday(d) is True
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 25),  # Saturday
        date(2025, 1, 26),  # Sunday (Republic Day coincides this year)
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


def test_business_days_between_excludes_independence_day():
    # Thu Aug 14 → Mon Aug 18: Fri Aug 15 closed, Sat-Sun weekend, Mon Aug 18 open.
    # Inclusive end / exclusive start ⇒ 1 business day (just Mon 18).
    n = business_days_between(date(2025, 8, 14), date(2025, 8, 18), Calendar.IN_NSE)
    assert n == 1


def test_is_business_day_helper_matches_adapter(adapter):
    d = date(2025, 6, 4)
    assert is_business_day(d, Calendar.IN_NSE) == adapter.is_business_day(d)
