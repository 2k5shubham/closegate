"""closegate_policy.fx — FX adapter Protocol + implementations tests (M7 D)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from closegate_policy.fx import (
    AdapterHealth,
    EcbDailyRatesAdapter,
    FixedRateAdapter,
    FxRate,
    FxRateAdapter,
    FxRateError,
    OpenExchangeRatesAdapter,
    configure_fixed_rates,
    get_fx_adapter,
    register_fx_adapter,
    _parse_ecb_xml,
)


# --- Protocol conformance ---------------------------------------------------


def test_fixed_adapter_satisfies_protocol():
    assert isinstance(FixedRateAdapter(), FxRateAdapter)


def test_ecb_adapter_satisfies_protocol():
    assert isinstance(EcbDailyRatesAdapter(), FxRateAdapter)


def test_oxr_adapter_satisfies_protocol():
    assert isinstance(OpenExchangeRatesAdapter(), FxRateAdapter)


# --- FixedRateAdapter -------------------------------------------------------


def test_fixed_same_currency_returns_one():
    a = FixedRateAdapter()
    rate = a.get_rate("USD", "USD", date(2026, 5, 22))
    assert rate.rate == Decimal("1")
    assert rate.source == "fixed"


def test_fixed_direct_pair_lookup():
    a = FixedRateAdapter(rates={("EUR", "USD"): Decimal("1.10")})
    rate = a.get_rate("EUR", "USD", date(2026, 5, 22))
    assert rate.rate == Decimal("1.10")


def test_fixed_inverse_pair_lookup():
    """USD→EUR derives from stored EUR→USD."""
    a = FixedRateAdapter(rates={("EUR", "USD"): Decimal("1.10")})
    rate = a.get_rate("USD", "EUR", date(2026, 5, 22))
    # 1 / 1.10
    assert rate.rate == Decimal("1") / Decimal("1.10")


def test_fixed_missing_pair_raises():
    a = FixedRateAdapter()
    with pytest.raises(FxRateError, match="no fixed FX rate"):
        a.get_rate("EUR", "JPY", date(2026, 5, 22))


def test_fixed_from_pair_strings_parses_policy_yaml_format():
    a = FixedRateAdapter.from_pair_strings({
        "EUR:USD": "1.10",
        "GBP:USD": "1.27",
        "USD:JPY": "150.5",
    })
    assert a.get_rate("EUR", "USD", date(2026, 5, 22)).rate == Decimal("1.10")
    assert a.get_rate("GBP", "USD", date(2026, 5, 22)).rate == Decimal("1.27")
    assert a.get_rate("USD", "JPY", date(2026, 5, 22)).rate == Decimal("150.5")


def test_fixed_from_pair_strings_rejects_bad_format():
    with pytest.raises(FxRateError, match="FROM:TO"):
        FixedRateAdapter.from_pair_strings({"badformat": "1.10"})


def test_fixed_case_insensitive():
    a = FixedRateAdapter(rates={("EUR", "USD"): Decimal("1.10")})
    rate = a.get_rate("eur", "usd", date(2026, 5, 22))
    assert rate.rate == Decimal("1.10")


def test_fixed_health_reports_pair_count():
    a = FixedRateAdapter(rates={("EUR", "USD"): Decimal("1.10")})
    h = a.health()
    assert h.healthy is True
    assert "1 pairs" in h.reason


# --- EcbDailyRatesAdapter ---------------------------------------------------


_FAKE_ECB_XML = """<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
                 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
  <gesmes:subject>Reference rates</gesmes:subject>
  <gesmes:Sender>
    <gesmes:name>European Central Bank</gesmes:name>
  </gesmes:Sender>
  <Cube>
    <Cube time="2026-05-22">
      <Cube currency="USD" rate="1.0843"/>
      <Cube currency="GBP" rate="0.8521"/>
      <Cube currency="JPY" rate="170.45"/>
      <Cube currency="INR" rate="90.10"/>
      <Cube currency="AUD" rate="1.6420"/>
    </Cube>
  </Cube>
</gesmes:Envelope>
"""


def test_ecb_xml_parse_extracts_rates():
    as_of, rates = _parse_ecb_xml(_FAKE_ECB_XML)
    assert as_of == date(2026, 5, 22)
    assert rates["USD"] == Decimal("1.0843")
    assert rates["JPY"] == Decimal("170.45")
    assert len(rates) == 5


def test_ecb_get_rate_eur_to_usd_uses_direct_rate():
    a = EcbDailyRatesAdapter()
    # Seed the cache directly to avoid HTTP.
    a._cache_eur_rates = {
        "USD": Decimal("1.0843"),
        "JPY": Decimal("170.45"),
    }
    a._cache_as_of = date(2026, 5, 22)
    from datetime import datetime, timezone
    a._cache_loaded_at = datetime.now(timezone.utc)
    rate = a.get_rate("EUR", "USD", date(2026, 5, 22))
    assert rate.rate == Decimal("1.0843")


def test_ecb_cross_rate_via_eur():
    """USD→JPY derives via (EUR/JPY) / (EUR/USD)."""
    a = EcbDailyRatesAdapter()
    a._cache_eur_rates = {
        "USD": Decimal("1.0843"),
        "JPY": Decimal("170.45"),
    }
    a._cache_as_of = date(2026, 5, 22)
    from datetime import datetime, timezone
    a._cache_loaded_at = datetime.now(timezone.utc)
    rate = a.get_rate("USD", "JPY", date(2026, 5, 22))
    assert rate.rate == Decimal("170.45") / Decimal("1.0843")


def test_ecb_unknown_currency_raises():
    a = EcbDailyRatesAdapter()
    a._cache_eur_rates = {"USD": Decimal("1.0843")}
    a._cache_as_of = date(2026, 5, 22)
    from datetime import datetime, timezone
    a._cache_loaded_at = datetime.now(timezone.utc)
    with pytest.raises(FxRateError, match="does not publish"):
        a.get_rate("EUR", "BTC", date(2026, 5, 22))


def test_ecb_cold_cache_fetch_fails_propagates():
    """First call with no cache + HTTP failure raises FxRateError."""
    a = EcbDailyRatesAdapter()
    with patch("httpx.get") as mock_get:
        mock_get.side_effect = OSError("network down")
        with pytest.raises(FxRateError, match="ECB feed unreachable"):
            a.get_rate("EUR", "USD", date(2026, 5, 22))


# --- OpenExchangeRatesAdapter (scaffold) -----------------------------------


def test_oxr_no_api_key_refuses(monkeypatch):
    monkeypatch.delenv("OPENEXCHANGERATES_APP_ID", raising=False)
    a = OpenExchangeRatesAdapter()
    with pytest.raises(FxRateError, match="not set"):
        a.get_rate("EUR", "USD", date(2026, 5, 22))


def test_oxr_with_api_key_raises_not_implemented(monkeypatch):
    monkeypatch.setenv("OPENEXCHANGERATES_APP_ID", "fake-key")
    a = OpenExchangeRatesAdapter()
    with pytest.raises(NotImplementedError, match="scaffold"):
        a.get_rate("EUR", "USD", date(2026, 5, 22))


# --- Registry --------------------------------------------------------------


def test_get_fx_adapter_default_is_fixed(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_FX_ADAPTER", raising=False)
    a = get_fx_adapter()
    assert a.name == "fixed"


def test_get_fx_adapter_from_env(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_FX_ADAPTER", "ecb_daily")
    a = get_fx_adapter()
    assert a.name == "ecb_daily"


def test_get_fx_adapter_unknown_raises():
    with pytest.raises(KeyError, match="Unknown FX adapter"):
        get_fx_adapter("not_real")


def test_configure_fixed_rates_registers_populated_adapter():
    adapter = configure_fixed_rates({"EUR:USD": "1.10", "GBP:USD": "1.27"})
    resolved = get_fx_adapter("fixed")
    assert resolved is adapter
    assert resolved.get_rate("EUR", "USD", date(2026, 5, 22)).rate == Decimal("1.10")


def test_register_custom_adapter_takes_effect():
    """Adopter pattern: subclass + register."""

    class CustomAdapter:
        name = "treasury_desk"

        def get_rate(self, from_currency, to_currency, as_of):
            return FxRate(from_currency, to_currency, Decimal("42"), as_of, self.name)

        def health(self):
            return AdapterHealth(name=self.name, healthy=True)

    register_fx_adapter("treasury_desk", CustomAdapter())
    a = get_fx_adapter("treasury_desk")
    assert a.name == "treasury_desk"
    assert a.get_rate("EUR", "USD", date(2026, 5, 22)).rate == Decimal("42")
