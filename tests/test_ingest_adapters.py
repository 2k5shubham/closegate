"""Ingestion adapters — contract conformance + Decimal-safe parsing."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from closegate_engine.ingest import (
    IngestedEntry,
    IngestionAdapter,
    Period,
    SourceKind,
)
from closegate_engine.ingest.bring_your_own import BringYourOwnAdapter
from closegate_engine.ingest.csv import CsvAdapter
from closegate_engine.ingest.json_seed import JsonSeedAdapter

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = REPO_ROOT / "seed"


# --- Period -------------------------------------------------------------------


def test_period_rejects_inverted_dates():
    with pytest.raises(ValueError, match="precede"):
        Period(key="x", label="x", start=date(2026, 5, 31), end=date(2026, 5, 1))


# --- json_seed adapter --------------------------------------------------------


def test_json_seed_adapter_protocol_conformance():
    adapter = JsonSeedAdapter(SEED_DIR)
    # Structural Protocol check — duck-typed at runtime.
    assert isinstance(adapter, IngestionAdapter)


def test_json_seed_adapter_loads_amounts_as_decimal():
    adapter = JsonSeedAdapter(SEED_DIR)
    period = adapter.list_periods()[0]
    entries = list(adapter.fetch_entries(period))
    assert entries  # non-empty
    for e in entries:
        assert isinstance(e.amount, Decimal), f"amount must be Decimal, got {type(e.amount)}"


def test_json_seed_adapter_yields_provenance():
    adapter = JsonSeedAdapter(SEED_DIR)
    period = adapter.list_periods()[0]
    e = next(adapter.fetch_entries(period))
    assert e.source_adapter == "json_seed"
    assert e.source_id == e.entry_id
    assert e.source_fingerprint  # non-empty
    assert e.ingested_at_utc.tzinfo is not None  # tz-aware


def test_json_seed_adapter_fetch_since_filter():
    adapter = JsonSeedAdapter(SEED_DIR)
    period = adapter.list_periods()[0]
    all_entries = list(adapter.fetch_entries(period))
    midpoint = sorted(e.ts for e in all_entries if e.ts)[len(all_entries) // 2]
    after = list(adapter.fetch_entries(period, since=midpoint))
    assert all(e.ts > midpoint for e in after if e.ts)
    assert len(after) < len(all_entries)


def test_json_seed_health_for_missing_dir(tmp_path):
    with pytest.raises(FileNotFoundError):
        JsonSeedAdapter(tmp_path / "does-not-exist")


def test_json_seed_health_when_dir_missing_files(tmp_path):
    pack = tmp_path / "empty-pack"
    pack.mkdir()
    adapter = JsonSeedAdapter(pack)
    health = adapter.health()
    assert health.healthy is False
    assert "Missing" in (health.reason or "")


def test_json_seed_schema_fingerprint_stable():
    a = JsonSeedAdapter(SEED_DIR)
    b = JsonSeedAdapter(SEED_DIR)
    assert a.schema_fingerprint() == b.schema_fingerprint()
    assert len(a.schema_fingerprint()) == 16


# --- csv adapter --------------------------------------------------------------


def _write_csv(tmp_path: Path, rows: list[dict]) -> Path:
    import csv as _csv

    p = tmp_path / "rows.csv"
    if not rows:
        p.write_text("")
        return p
    with p.open("w", newline="") as fp:
        w = _csv.DictWriter(fp, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return p


def test_csv_adapter_decimal_round_trip(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            {
                "id": "TX-1",
                "code": "1100",
                "name": "Cash",
                "amt": "1234.56",
                "ccy": "USD",
                "when": "2026-04-30T15:30:00+00:00",
            },
        ],
    )
    adapter = CsvAdapter(
        path=path,
        side="GL",
        column_map={
            "entry_id": "id",
            "account_code": "code",
            "account_name": "name",
            "amount": "amt",
            "currency": "ccy",
            "ts": "when",
        },
    )
    period = adapter.list_periods()[0]
    entries = list(adapter.fetch_entries(period))
    assert len(entries) == 1
    e = entries[0]
    assert e.amount == Decimal("1234.56")
    assert isinstance(e.amount, Decimal)
    assert e.currency == "USD"
    assert e.ts == datetime(2026, 4, 30, 15, 30, tzinfo=UTC)


def test_csv_adapter_rejects_naive_timestamp_without_default(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            {
                "id": "x",
                "code": "1",
                "name": "n",
                "amt": "1.00",
                "ccy": "USD",
                "when": "2026-04-30T15:30:00",
            },
        ],
    )
    adapter = CsvAdapter(
        path=path,
        side="GL",
        column_map={
            "entry_id": "id",
            "account_code": "code",
            "account_name": "name",
            "amount": "amt",
            "currency": "ccy",
            "ts": "when",
        },
    )
    with pytest.raises(ValueError, match="naive"):
        list(adapter.fetch_entries(adapter.list_periods()[0]))


def test_csv_adapter_applies_timezone_default(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            {
                "id": "x",
                "code": "1",
                "name": "n",
                "amt": "1.00",
                "ccy": "USD",
                "when": "2026-04-30T15:30:00",
            },
        ],
    )
    adapter = CsvAdapter(
        path=path,
        side="GL",
        column_map={
            "entry_id": "id",
            "account_code": "code",
            "account_name": "name",
            "amount": "amt",
            "currency": "ccy",
            "ts": "when",
        },
        timezone_default="America/New_York",
    )
    e = next(adapter.fetch_entries(adapter.list_periods()[0]))
    assert e.ts is not None
    assert e.ts.tzinfo is not None


def test_csv_adapter_missing_required_column(tmp_path):
    path = _write_csv(tmp_path, [{"a": "1"}])
    with pytest.raises(ValueError, match="missing required fields"):
        CsvAdapter(
            path=path,
            side="GL",
            column_map={"entry_id": "a"},  # missing amount, currency, ts, etc.
        )


def test_csv_adapter_unknown_field_in_map(tmp_path):
    path = _write_csv(tmp_path, [{"a": "1"}])
    with pytest.raises(ValueError, match="unknown fields"):
        CsvAdapter(
            path=path,
            side="GL",
            column_map={
                "entry_id": "a",
                "account_code": "a",
                "account_name": "a",
                "amount": "a",
                "currency": "a",
                "ts": "a",
                "what_is_this": "a",  # unknown
            },
        )


def test_csv_adapter_amount_garbage_raises(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            {
                "id": "x",
                "code": "1",
                "name": "n",
                "amt": "not-a-number",
                "ccy": "USD",
                "when": "2026-04-30T15:30:00Z",
            },
        ],
    )
    adapter = CsvAdapter(
        path=path,
        side="GL",
        column_map={
            "entry_id": "id",
            "account_code": "code",
            "account_name": "name",
            "amount": "amt",
            "currency": "ccy",
            "ts": "when",
        },
    )
    with pytest.raises(ValueError, match="cannot parse amount"):
        list(adapter.fetch_entries(adapter.list_periods()[0]))


# --- bring_your_own adapter ---------------------------------------------------


def test_byo_adapter_requires_byo_prefix():
    with pytest.raises(ValueError, match="byo-"):
        BringYourOwnAdapter(
            name="custom",
            source_kind=SourceKind.GL,
            periods=[],
            yielder=lambda p: iter([]),
            schema_fingerprint="x",
        )


def test_byo_adapter_yields_user_function():
    sample = IngestedEntry(
        side="GL",
        entry_id="X-1",
        source_adapter="byo-test",
        source_id="X-1",
        source_fingerprint="abc",
        ingested_at_utc=datetime(2026, 5, 14, tzinfo=UTC),
        account_code="1000",
        account_name="Test",
        amount=Decimal("100.00"),
        currency="USD",
        ts=datetime(2026, 5, 14, tzinfo=UTC),
    )

    def yielder(period: Period):
        yield sample

    adapter = BringYourOwnAdapter(
        name="byo-test",
        source_kind=SourceKind.GL,
        periods=[Period(key="2026-05", label="May", start=date(2026, 5, 1), end=date(2026, 5, 31))],
        yielder=yielder,
        schema_fingerprint="byo-test/v1",
    )
    out = list(adapter.fetch_entries(adapter.list_periods()[0]))
    assert out == [sample]


def test_byo_adapter_health_always_true_by_construction():
    adapter = BringYourOwnAdapter(
        name="byo-x",
        source_kind=SourceKind.GL,
        periods=[],
        yielder=lambda p: iter([]),
        schema_fingerprint="x",
    )
    assert adapter.health().healthy is True
