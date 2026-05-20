"""csv adapter: generic CSV ingestion with explicit column-mapping config.

CSV is the long-tail format — every ERP can export it, and pilots often start
here. This adapter is deliberately strict: every required field must be mapped,
amount values must parse cleanly to Decimal (no silent float coercion), and
timestamps must include explicit timezone information.

Example:

    adapter = CsvAdapter(
        path="exports/april_gl.csv",
        side="GL",
        column_map={
            "entry_id": "JournalRef",
            "account_code": "AccountCode",
            "account_name": "AccountName",
            "amount": "Amount",
            "currency": "Currency",
            "ts": "PostingDate",
            "counterparty": "Vendor",        # optional
            "reference": "ReferenceNumber",  # optional
        },
        timezone_default="America/New_York",  # only used when ts has no offset
    )
"""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from closegate_policy.clock import gate_now_utc
from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)

_SCHEMA_VERSION = "csv/v1"

REQUIRED_FIELDS = {"entry_id", "account_code", "account_name", "amount", "currency", "ts"}
OPTIONAL_FIELDS = {"counterparty", "reference", "entity_id"}
ALL_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS


class CsvAdapter:
    name = "csv"
    source_kind = SourceKind.GL  # caller can override per-instance

    def __init__(
        self,
        path: Path | str,
        *,
        side: Literal["GL", "SL"],
        column_map: dict[str, str],
        timezone_default: str | None = None,
        source_kind: SourceKind = SourceKind.GL,
    ):
        self.path = Path(path)
        self.side = side
        self.column_map = column_map
        self.timezone_default = timezone_default
        self.source_kind = source_kind
        # Validate the column map covers every required field — fail at
        # construction, not at first row.
        missing = REQUIRED_FIELDS - set(column_map)
        if missing:
            raise ValueError(
                f"CsvAdapter column_map missing required fields: {sorted(missing)}"
            )
        unknown = set(column_map) - ALL_FIELDS
        if unknown:
            raise ValueError(
                f"CsvAdapter column_map has unknown fields: {sorted(unknown)}; "
                f"valid: {sorted(ALL_FIELDS)}"
            )
        if not self.path.is_file():
            raise FileNotFoundError(f"CSV file not found: {self.path}")

    # --- Lifecycle ------------------------------------------------------------

    def list_periods(self) -> list[Period]:
        # CSVs are batch snapshots. We compute one period covering all rows so
        # business-day arithmetic still works against the file.
        timestamps = [r.ts.date() for r in self._iter_rows() if r.ts]
        if not timestamps:
            today = gate_now_utc().date()
            return [Period(key="csv", label=str(self.path.name), start=today, end=today)]
        return [
            Period(
                key=f"csv-{min(timestamps).isoformat()}",
                label=str(self.path.name),
                start=min(timestamps),
                end=max(timestamps),
            )
        ]

    def fetch_entries(
        self,
        period: Period,
        *,
        since: datetime | None = None,
    ) -> Iterator[IngestedEntry]:
        for entry in self._iter_rows():
            if since is not None and entry.ts is not None and entry.ts <= since:
                continue
            yield entry

    def health(self) -> AdapterHealth:
        if not self.path.is_file():
            return AdapterHealth(name=self.name, healthy=False, reason=f"missing: {self.path}")
        return AdapterHealth(name=self.name, healthy=True, last_success_utc=gate_now_utc())

    def schema_fingerprint(self) -> str:
        cols = ",".join(sorted(self.column_map.keys()))
        return hashlib.sha256(f"{_SCHEMA_VERSION}:{self.side}:{cols}".encode()).hexdigest()[:16]

    # --- Row parsing ----------------------------------------------------------

    def _iter_rows(self) -> Iterator[IngestedEntry]:
        ingested = gate_now_utc()
        with self.path.open(newline="") as fp:
            reader = csv.DictReader(fp)
            row_n = 0
            for row in reader:
                row_n += 1
                yield self._parse_row(row, row_n=row_n, ingested=ingested)

    def _parse_row(self, row: dict[str, str], *, row_n: int, ingested: datetime) -> IngestedEntry:
        try:
            amount = Decimal(row[self.column_map["amount"]].strip())
        except (KeyError, InvalidOperation) as exc:
            raise ValueError(
                f"CSV row {row_n}: cannot parse amount column "
                f"{self.column_map['amount']!r}: {exc}"
            ) from exc
        ts_raw = row[self.column_map["ts"]].strip()
        ts = self._parse_ts(ts_raw, row_n=row_n)
        return IngestedEntry(
            side=self.side,
            entry_id=row[self.column_map["entry_id"]].strip(),
            source_adapter=self.name,
            source_id=row[self.column_map["entry_id"]].strip(),
            source_fingerprint=self.schema_fingerprint(),
            ingested_at_utc=ingested,
            account_code=row[self.column_map["account_code"]].strip(),
            account_name=row[self.column_map["account_name"]].strip(),
            amount=amount,
            currency=row[self.column_map["currency"]].strip().upper(),
            counterparty=self._opt(row, "counterparty"),
            reference=self._opt(row, "reference"),
            entity_id=self._opt(row, "entity_id"),
            ts=ts,
            raw=dict(row),
        )

    def _opt(self, row: dict, field: str) -> str | None:
        col = self.column_map.get(field)
        if col is None:
            return None
        v = row.get(col, "").strip()
        return v or None

    def _parse_ts(self, raw: str, *, row_n: int) -> datetime:
        # Accept ISO 8601 with offset. If naive, attach timezone_default if set.
        try:
            ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                f"CSV row {row_n}: cannot parse timestamp {raw!r}: {exc}"
            ) from exc
        if ts.tzinfo is None:
            if self.timezone_default is None:
                raise ValueError(
                    f"CSV row {row_n}: timestamp {raw!r} is naive (no tz offset) and "
                    f"CsvAdapter has no timezone_default — refusing to guess. "
                    f"Set timezone_default='America/New_York' (or similar) on the adapter."
                )
            ts = ts.replace(tzinfo=ZoneInfo(self.timezone_default))
        return ts
