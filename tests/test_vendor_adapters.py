"""Tests for the M3.4 vendor ingestion adapter scaffolds.

Each scaffold implements the IngestionAdapter Protocol with working
``name``, ``source_kind``, ``health``, ``list_periods``, and
``schema_fingerprint``; ``fetch_entries`` is the adopter extension
point and raises ``NotImplementedError`` until wired.

These tests pin the contract so a future SDK upgrade or refactor can't
silently break the Protocol shape.
"""

from __future__ import annotations

import pytest
from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestionAdapter,
    Period,
    SourceKind,
)
from closegate_engine.ingest.vendors import (
    CodatAdapter,
    MercuryAdapter,
    MergeAdapter,
    NetSuiteAdapter,
    PlaidAdapter,
    QuickBooksAdapter,
    StripeAdapter,
)

# ---------------------------------------------------------------------------
# Adapter registry — the closed set we ship in M3.4
# ---------------------------------------------------------------------------


def _adapters() -> list[tuple[str, IngestionAdapter]]:
    """Construct one of each, with placeholder credentials."""
    return [
        ("stripe", StripeAdapter(account_id="acct_TEST")),
        ("plaid", PlaidAdapter(access_token="access-test", institution_id="ins_TEST")),
        ("mercury", MercuryAdapter(account_id="merc_TEST")),
        ("quickbooks", QuickBooksAdapter(realm_id="9341452111", environment="sandbox")),
        ("netsuite", NetSuiteAdapter(account_id="123456_SB1")),
        ("codat", CodatAdapter(company_id="codat_co_TEST", platform="qbo")),
        ("merge", MergeAdapter(linked_account_id="la_TEST", integration="quickbooks")),
    ]


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name,adapter", _adapters())
def test_adapter_satisfies_protocol(name: str, adapter):
    assert isinstance(adapter, IngestionAdapter), (
        f"{name} does not satisfy IngestionAdapter Protocol"
    )


@pytest.mark.parametrize("name,adapter", _adapters())
def test_adapter_declares_name_and_source_kind(name: str, adapter):
    assert adapter.name == name
    assert isinstance(adapter.source_kind, SourceKind)


@pytest.mark.parametrize("name,adapter", _adapters())
def test_list_periods_returns_periods(name: str, adapter):
    periods = adapter.list_periods()
    assert isinstance(periods, list) and len(periods) > 0
    for p in periods:
        assert isinstance(p, Period)
        assert p.start <= p.end
        assert p.key
        assert p.label


@pytest.mark.parametrize("name,adapter", _adapters())
def test_fetch_entries_raises_not_implemented(name: str, adapter):
    """Scaffolds must guide adopters to wire the real fetch."""
    period = adapter.list_periods()[0]
    with pytest.raises(NotImplementedError) as exc_info:
        next(adapter.fetch_entries(period))
    msg = str(exc_info.value)
    assert "scaffold" in msg.lower() or "subclass" in msg.lower()
    assert name in msg.lower() or "documentation/integrations" in msg


@pytest.mark.parametrize("name,adapter", _adapters())
def test_schema_fingerprint_is_stable_per_construction(name: str, adapter):
    """Same adapter instance → same fingerprint across calls."""
    fp1 = adapter.schema_fingerprint()
    fp2 = adapter.schema_fingerprint()
    assert fp1 == fp2
    assert len(fp1) == 16  # all scaffolds use a 16-char hex digest


@pytest.mark.parametrize("name,adapter", _adapters())
def test_health_reports_unhealthy_without_credentials(name: str, adapter, monkeypatch):
    """No env vars → health is False with a 'reason' field."""
    # Wipe every env var any adapter could rely on.
    for var in (
        "STRIPE_API_KEY",
        "PLAID_CLIENT_ID",
        "PLAID_SECRET",
        "MERCURY_API_TOKEN",
        "QBO_ACCESS_TOKEN",
        "QBO_REFRESH_TOKEN",
        "NS_CONSUMER_KEY",
        "NS_CONSUMER_SECRET",
        "NS_TOKEN_ID",
        "NS_TOKEN_SECRET",
        "CODAT_API_KEY",
        "MERGE_API_KEY",
        "MERGE_ACCOUNT_TOKEN",
    ):
        monkeypatch.delenv(var, raising=False)
    h = adapter.health()
    assert isinstance(h, AdapterHealth)
    assert h.name == name
    assert h.healthy is False
    assert h.reason is not None


# ---------------------------------------------------------------------------
# Stable source_kind mapping (regression guard)
# ---------------------------------------------------------------------------


def test_source_kinds_match_design():
    """The vendor adapters split across BANK / SUBLEDGER / GL by design."""
    mapping = {n: a.source_kind for n, a in _adapters()}
    assert mapping == {
        "stripe": SourceKind.SUBLEDGER,
        "plaid": SourceKind.BANK,
        "mercury": SourceKind.BANK,
        "quickbooks": SourceKind.GL,
        "netsuite": SourceKind.GL,
        "codat": SourceKind.GL,
        "merge": SourceKind.GL,
    }


# ---------------------------------------------------------------------------
# Schema fingerprint is sensitive to identity-relevant config
# ---------------------------------------------------------------------------


def test_stripe_fingerprint_varies_with_account():
    a = StripeAdapter(account_id="acct_A")
    b = StripeAdapter(account_id="acct_B")
    assert a.schema_fingerprint() != b.schema_fingerprint()


def test_quickbooks_fingerprint_varies_with_environment():
    a = QuickBooksAdapter(realm_id="R1", environment="sandbox")
    b = QuickBooksAdapter(realm_id="R1", environment="production")
    assert a.schema_fingerprint() != b.schema_fingerprint()


def test_netsuite_fingerprint_varies_with_subsidiary():
    a = NetSuiteAdapter(account_id="A", subsidiary_id="1")
    b = NetSuiteAdapter(account_id="A", subsidiary_id="2")
    assert a.schema_fingerprint() != b.schema_fingerprint()


def test_codat_fingerprint_varies_with_platform():
    """A customer migrating QBO → Xero on Codat shows as a schema change."""
    a = CodatAdapter(company_id="co_X", platform="qbo")
    b = CodatAdapter(company_id="co_X", platform="xero")
    assert a.schema_fingerprint() != b.schema_fingerprint()


def test_merge_fingerprint_varies_with_integration():
    """A customer migrating QBO → NetSuite on Merge shows as a schema change."""
    a = MergeAdapter(linked_account_id="la_X", integration="quickbooks")
    b = MergeAdapter(linked_account_id="la_X", integration="netsuite")
    assert a.schema_fingerprint() != b.schema_fingerprint()
