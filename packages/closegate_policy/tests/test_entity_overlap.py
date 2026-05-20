"""Tests for the multi-tz close-overlap detection (M2.4)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from closegate_policy.entity_overlap import (
    EntityCloseConfig,
    close_instant_utc,
    detect_overlap_windows,
    overlap_analysis_to_dict,
    parse_entities_from_dicts,
)


# ---------------------------------------------------------------------------
# Per-entity cutoff resolution
# ---------------------------------------------------------------------------


def test_us_eastern_close_in_april_resolves_to_utc():
    """April 30, 23:59 New York (EDT, UTC-4) → 03:59 May 1 UTC."""
    entity = EntityCloseConfig(
        entity_id="us", name="US", timezone="America/New_York"
    )
    out = close_instant_utc(entity, date(2026, 4, 30))
    assert out == datetime(2026, 5, 1, 3, 59, tzinfo=timezone.utc)


def test_uk_close_in_april_is_an_hour_offset():
    """UK in April is BST (UTC+1); 23:59 local → 22:59 UTC same day."""
    entity = EntityCloseConfig(
        entity_id="uk", name="UK", timezone="Europe/London"
    )
    out = close_instant_utc(entity, date(2026, 4, 30))
    assert out == datetime(2026, 4, 30, 22, 59, tzinfo=timezone.utc)


def test_de_close_is_two_hours_offset_in_summer():
    """Berlin in April is CEST (UTC+2); 23:59 local → 21:59 UTC same day."""
    entity = EntityCloseConfig(
        entity_id="de", name="DE", timezone="Europe/Berlin"
    )
    out = close_instant_utc(entity, date(2026, 4, 30))
    assert out == datetime(2026, 4, 30, 21, 59, tzinfo=timezone.utc)


def test_winter_close_handles_dst_transition():
    """January = no DST anywhere; New York is EST (UTC-5)."""
    entity = EntityCloseConfig(
        entity_id="us", name="US", timezone="America/New_York"
    )
    out = close_instant_utc(entity, date(2026, 1, 31))
    assert out == datetime(2026, 2, 1, 4, 59, tzinfo=timezone.utc)


def test_custom_cutoff_time_respected():
    entity = EntityCloseConfig(
        entity_id="us", name="US", timezone="America/New_York",
        cutoff_time="17:00",
    )
    out = close_instant_utc(entity, date(2026, 4, 30))
    # 17:00 EDT = 21:00 UTC same day
    assert out == datetime(2026, 4, 30, 21, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Overlap detection — single + same-tz cases
# ---------------------------------------------------------------------------


def test_single_entity_has_no_overlap():
    out = detect_overlap_windows(
        [EntityCloseConfig("us", "US", "America/New_York")],
        date(2026, 4, 30),
    )
    assert out.has_overlap is False
    assert out.overlap_windows == []
    assert len(out.entity_closes) == 1


def test_two_entities_in_same_timezone_no_overlap():
    out = detect_overlap_windows(
        [
            EntityCloseConfig("us-east", "East", "America/New_York"),
            EntityCloseConfig("us-east-2", "East-2", "America/New_York"),
        ],
        date(2026, 4, 30),
    )
    assert out.has_overlap is False


# ---------------------------------------------------------------------------
# Overlap detection — the holdco scenario
# ---------------------------------------------------------------------------


def test_three_entity_holdco_produces_two_overlap_windows():
    """The seeds/holdco scenario: US + UK + DE.

    Close-time order in UTC: DE (21:59) < UK (22:59) < US (03:59 next day).
    Two windows: DE-vs-UK (1hr) and UK-vs-US (5hr).
    """
    out = detect_overlap_windows(
        [
            EntityCloseConfig("us-parent", "US Parent", "America/New_York"),
            EntityCloseConfig("uk-sub", "UK Sub", "Europe/London"),
            EntityCloseConfig("de-sub", "DE Sub", "Europe/Berlin"),
        ],
        date(2026, 4, 30),
    )
    assert out.has_overlap is True
    assert len(out.overlap_windows) == 2

    # Sorted by earliest_close ascending.
    first, second = out.overlap_windows
    assert first.duration_hours == 1.0
    assert "de-sub" in first.entities_already_closed
    assert "uk-sub" in first.entities_still_open

    assert second.duration_hours == 5.0
    assert {"de-sub", "uk-sub"} == set(second.entities_already_closed)
    assert second.entities_still_open == ["us-parent"]


def test_overlap_window_straddling_utc_midnight_is_flagged():
    """The US-vs-UK gap crosses UTC midnight; the within-Europe gap doesn't."""
    out = detect_overlap_windows(
        [
            EntityCloseConfig("us", "US", "America/New_York"),
            EntityCloseConfig("uk", "UK", "Europe/London"),
            EntityCloseConfig("de", "DE", "Europe/Berlin"),
        ],
        date(2026, 4, 30),
    )
    de_uk = out.overlap_windows[0]   # DE 21:59 → UK 22:59 UTC, same day
    uk_us = out.overlap_windows[1]   # UK 22:59 Apr 30 → US 03:59 May 1 UTC

    assert de_uk.straddles_utc_midnight is False
    assert uk_us.straddles_utc_midnight is True


def test_entity_closes_sorted_by_close_time():
    out = detect_overlap_windows(
        [
            EntityCloseConfig("us", "US", "America/New_York"),
            EntityCloseConfig("de", "DE", "Europe/Berlin"),
            EntityCloseConfig("uk", "UK", "Europe/London"),
        ],
        date(2026, 4, 30),
    )
    ids = [c.entity_id for c in out.entity_closes]
    assert ids == ["de", "uk", "us"]


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_empty_input_is_no_overlap():
    out = detect_overlap_windows([], date(2026, 4, 30))
    assert out.has_overlap is False
    assert out.overlap_windows == []
    assert out.entity_closes == []


def test_cutoff_time_at_noon_still_works():
    entity = EntityCloseConfig(
        entity_id="us", name="US", timezone="America/New_York",
        cutoff_time="12:00",
    )
    out = close_instant_utc(entity, date(2026, 4, 30))
    assert out == datetime(2026, 4, 30, 16, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Serialization for the wire
# ---------------------------------------------------------------------------


def test_to_dict_round_trip_holdco_scenario():
    out = detect_overlap_windows(
        [
            EntityCloseConfig("us", "US", "America/New_York"),
            EntityCloseConfig("uk", "UK", "Europe/London"),
            EntityCloseConfig("de", "DE", "Europe/Berlin"),
        ],
        date(2026, 4, 30),
    )
    payload = overlap_analysis_to_dict(out)
    assert payload["has_overlap"] is True
    assert payload["period_end_date"] == "2026-04-30"
    assert len(payload["entity_closes"]) == 3
    assert len(payload["overlap_windows"]) == 2
    # All datetimes serialize as ISO 8601 with offset (UTC explicit).
    for c in payload["entity_closes"]:
        assert c["close_at_utc"].endswith("+00:00")


def test_parse_entities_from_dicts_handles_missing_cutoff():
    rows = [
        {
            "entity_id": "us",
            "name": "US",
            "timezone": "America/New_York",
            # cutoff_time omitted
        },
    ]
    out = parse_entities_from_dicts(rows)
    assert len(out) == 1
    assert out[0].cutoff_time == "23:59"  # default


def test_parse_entities_from_dicts_respects_explicit_cutoff():
    rows = [
        {"entity_id": "us", "name": "US",
         "timezone": "America/New_York", "cutoff_time": "17:30"},
    ]
    out = parse_entities_from_dicts(rows)
    assert out[0].cutoff_time == "17:30"
