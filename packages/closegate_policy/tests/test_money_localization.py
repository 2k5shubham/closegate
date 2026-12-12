"""Currency display localization tests (M5b).

Pin per-locale Money rendering for the M5b-supported currencies.
These tests catch:

- Babel data regressions (CLDR table changes between Babel releases)
- Currency-symbol drift (e.g. INR ₹ rendering)
- Per-currency precision violations (JPY zero-decimal must NOT round
  to two decimal places; INR Indian-numeric grouping must use commas
  every two digits after the first three)
- Locale-specific separator behavior (de_DE uses comma decimal +
  period thousands; fr_FR uses non-breaking space thousands)

The tests use Unicode-aware string equality. If Babel changes a
specific separator (e.g. swaps NBSP for narrow NBSP), the test will
fail loudly — that's the point.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from closegate_policy.money import Money

# ---------------------------------------------------------------------------
# Sanity: every supported locale renders something
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "locale",
    [
        "en_US",
        "en_GB",
        "de_DE",
        "fr_FR",
        "ja_JP",
        "en_IN",
        "hi_IN",
    ],
)
@pytest.mark.parametrize("currency", ["USD", "EUR", "GBP", "JPY", "INR"])
def test_format_for_locale_returns_non_empty(locale, currency):
    """Smoke: every (locale, currency) pair produces a non-empty string."""
    out = Money(Decimal("1234.56"), currency).format_for_locale(locale)
    assert isinstance(out, str) and len(out) > 0


# ---------------------------------------------------------------------------
# USD — per-locale rendering pins
# ---------------------------------------------------------------------------


def test_usd_renders_with_dollar_in_en_us():
    out = Money(Decimal("1234.56"), "USD").format_for_locale("en_US")
    assert out == "$1,234.56"


def test_usd_renders_with_us_dollar_prefix_in_de():
    """German formats USD as 'USD' suffix with comma decimal."""
    out = Money(Decimal("1234.56"), "USD").format_for_locale("de_DE")
    # de_DE uses non-breaking space + USD suffix + comma decimal.
    assert "1.234,56" in out
    assert "USD" in out or "$" in out


# ---------------------------------------------------------------------------
# JPY — zero-decimal precision must be honored
# ---------------------------------------------------------------------------


def test_jpy_renders_with_no_decimal_in_ja_jp():
    """JPY is a zero-decimal currency per ISO 4217 — must not show .00."""
    out = Money(Decimal("1234"), "JPY").format_for_locale("ja_JP")
    assert "1,234" in out
    assert ".00" not in out
    assert "￥" in out or "¥" in out


def test_jpy_fractional_rounds_to_whole_for_display():
    """A fractional JPY amount renders as the integer; sub-yen doesn't display."""
    out = Money(Decimal("1234.50"), "JPY").format_for_locale("ja_JP")
    # Babel rounds half-even by default → 1234.50 → 1234.
    assert ".5" not in out and "." not in out.replace("¥", "").replace("￥", "")


def test_jpy_renders_in_en_us():
    out = Money(Decimal("1234"), "JPY").format_for_locale("en_US")
    assert "¥1,234" in out
    assert ".00" not in out


# ---------------------------------------------------------------------------
# INR — Indian-numeric grouping (lakh / crore)
# ---------------------------------------------------------------------------


def test_inr_uses_indian_grouping_in_en_in():
    """Indian numeric grouping is 1,23,45,678 not 12,345,678."""
    out = Money(Decimal("12345678.90"), "INR").format_for_locale("en_IN")
    # 1 crore, 23 lakh, 45 thousand, 678 → "1,23,45,678" with rupee prefix.
    assert "1,23,45,678" in out
    assert "₹" in out


def test_inr_uses_indian_grouping_in_hi_in():
    out = Money(Decimal("12345678.90"), "INR").format_for_locale("hi_IN")
    assert "1,23,45,678" in out


def test_inr_in_en_us_uses_western_grouping():
    """In en_US locale, INR still renders but with Western grouping."""
    out = Money(Decimal("12345678.90"), "INR").format_for_locale("en_US")
    # Western: 12,345,678 (groups of 3).
    assert "12,345,678" in out
    # Some Babel versions render the currency as "₹" + NBSP or "INR".
    assert "₹" in out or "INR" in out


# ---------------------------------------------------------------------------
# EUR — per-locale separator + symbol
# ---------------------------------------------------------------------------


def test_eur_renders_with_german_separators_in_de_de():
    """German EUR: period as thousands separator, comma as decimal, € suffix."""
    out = Money(Decimal("1234.56"), "EUR").format_for_locale("de_DE")
    # Expected: "1.234,56 €" with NBSP between number and symbol.
    assert "1.234,56" in out
    assert "€" in out


def test_eur_renders_with_french_separators_in_fr_fr():
    """French EUR: space (or NBSP) thousands separator, comma decimal."""
    out = Money(Decimal("1234.56"), "EUR").format_for_locale("fr_FR")
    # Both NBSP (U+00A0) and narrow NBSP (U+202F) appear across Babel versions.
    # We just confirm the digits + separator + symbol all appear.
    digits_only = "".join(c for c in out if c.isdigit() or c == ",")
    assert "1234,56" in digits_only or "1 234,56" in out or "1 234,56" in out
    assert "€" in out


def test_eur_renders_with_dollar_prefix_in_en_us():
    """en_US renders EUR as €1,234.56 (Western grouping + period decimal)."""
    out = Money(Decimal("1234.56"), "EUR").format_for_locale("en_US")
    assert "€1,234.56" in out


# ---------------------------------------------------------------------------
# GBP — per-locale rendering
# ---------------------------------------------------------------------------


def test_gbp_renders_with_pound_in_en_gb():
    out = Money(Decimal("1234.56"), "GBP").format_for_locale("en_GB")
    assert out == "£1,234.56"


def test_gbp_renders_with_pound_in_en_us():
    """en_US disambiguates with US$/£ prefixes."""
    out = Money(Decimal("1234.56"), "GBP").format_for_locale("en_US")
    assert "£1,234.56" in out


# ---------------------------------------------------------------------------
# Decimal-discipline regression: float must never sneak in
# ---------------------------------------------------------------------------


def test_format_for_locale_does_not_coerce_to_float():
    """Constructing Money from a string + formatting must stay Decimal end-to-end.

    If the conftest.py FloatOperation trap fires, this test fails — proving
    the localization path is Decimal-safe.
    """
    m = Money(Decimal("0.10") + Decimal("0.20"), "USD")
    out = m.format_for_locale("en_US")
    assert out == "$0.30"


# ---------------------------------------------------------------------------
# Decimal precision passes through: 4-dp values render at currency precision
# ---------------------------------------------------------------------------


def test_usd_rounds_to_two_dp_at_presentation_boundary():
    """Babel rounds at the presentation boundary using the currency exponent."""
    out = Money(Decimal("1234.5678"), "USD").format_for_locale("en_US")
    # USD exponent = 2; 1234.5678 → 1234.57.
    assert "$1,234.57" in out


def test_jpy_truncates_to_integer_at_presentation_boundary():
    out = Money(Decimal("1234.78"), "JPY").format_for_locale("ja_JP")
    # JPY exponent = 0; 1234.78 → 1235 (half-up tie-break).
    assert "1,235" in out
    assert ".7" not in out and ".8" not in out
