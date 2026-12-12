"""closegate_policy.calendar — JP_TSE adapter tests.

Tokyo Stock Exchange trading days via ``pandas_market_calendars``'s
``XTKS`` calendar. The exchange closes for Japanese national holidays
plus its own year-end break (Dec 31 + Jan 2-3 historically). Weekends
also close — market calendars treat Sat/Sun as non-trading days, so
``is_holiday`` returns True for them.

These tests pin the headline dates and weekend behavior so a library
upgrade can't silently shift business-day arithmetic.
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
    return for_calendar(Calendar.JP_TSE)


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 1),  # New Year's Day
        date(2025, 5, 5),  # Children's Day (Golden Week)
        date(2025, 11, 3),  # Culture Day
    ],
)
def test_jp_national_holidays_are_holidays(adapter, d: date):
    assert adapter.is_holiday(d) is True
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 1, 25),  # Saturday
        date(2025, 1, 26),  # Sunday
    ],
)
def test_weekends_are_not_business_days(adapter, d: date):
    """Market calendars treat weekends as non-trading days."""
    assert adapter.is_business_day(d) is False


@pytest.mark.parametrize(
    "d",
    [
        date(2025, 6, 4),  # Wednesday
        date(2025, 10, 1),  # Wednesday
    ],
)
def test_ordinary_weekdays_are_business_days(adapter, d: date):
    assert adapter.is_business_day(d) is True


def test_business_days_between_excludes_golden_week():
    # Golden Week 2025: May 3 (Sat), 4 (Sun), 5 (Mon, Children's Day),
    # 6 (Tue, observed Children's Day for the Sunday).
    # From Fri May 2 → Wed May 7: Mon-Tue closed, Wed May 7 open = 1 biz day.
    n = business_days_between(date(2025, 5, 2), date(2025, 5, 7), Calendar.JP_TSE)
    assert n == 1


def test_is_business_day_helper_matches_adapter(adapter):
    d = date(2025, 6, 4)
    assert is_business_day(d, Calendar.JP_TSE) == adapter.is_business_day(d)
