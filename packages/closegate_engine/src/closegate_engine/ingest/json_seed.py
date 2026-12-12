"""json_seed adapter: reads the seed JSON packs (gl_entries.json + sl_entries.json).

This is the reference adapter used by the demo. It accepts both formats:
  - amount as JSON string ("21196.16")  — synthetic seed packs (M0.3 generator output)
  - amount as JSON number (21196.16)    — legacy seed (parsed via parse_float=Decimal)

Either way Decimal lands without a float intermediate.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from closegate_policy.clock import gate_now_utc

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)

_SCHEMA_VERSION = "json_seed/v1"


def _amount_to_decimal(raw) -> Decimal:
    """Coerce a JSON value to Decimal without ever creating a float."""
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, (str, int)):
        return Decimal(raw)
    if isinstance(raw, float):
        # Defensive — should not happen because json.loads uses parse_float=Decimal.
        return Decimal(str(raw))
    raise TypeError(f"Cannot interpret amount of type {type(raw).__name__}: {raw!r}")


class JsonSeedAdapter:
    """Adapter that reads gl_entries.json + sl_entries.json from a seed pack dir.

    Single-period adapter — the seed is a snapshot, not a time-series. The
    `period` returned by list_periods() is a synthetic placeholder so the
    standard adapter lifecycle works.
    """

    name = "json_seed"
    source_kind = SourceKind.GL  # pack contains both GL and SL; primary is GL

    def __init__(self, pack_dir: Path | str):
        self.pack_dir = Path(pack_dir)
        if not self.pack_dir.is_dir():
            raise FileNotFoundError(f"Seed pack directory not found: {self.pack_dir}")

    # --- Lifecycle methods ----------------------------------------------------

    def list_periods(self) -> list[Period]:
        # The seed JSONs cover one logical close period; we synthesize a Period
        # from the min/max of timestamps in the GL file so business-day arithmetic
        # against this pack is meaningful.
        gl = self._load("gl_entries.json")
        if not gl:
            today = gate_now_utc().date()
            return [Period(key="seed", label="Seed pack", start=today, end=today)]
        timestamps = [self._parse_ts(r["timestamp"]).date() for r in gl]
        return [
            Period(
                key=f"seed-{min(timestamps).isoformat()}",
                label="Seed pack",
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
        ingested = gate_now_utc()
        for side, filename in (("GL", "gl_entries.json"), ("SL", "sl_entries.json")):
            for row in self._load(filename):
                ts = self._parse_ts(row["timestamp"])
                if since is not None and ts <= since:
                    continue
                fingerprint = self._fingerprint_row(row)
                yield IngestedEntry(
                    side=side,
                    entry_id=row["entry_id"],
                    source_adapter=self.name,
                    source_id=row["entry_id"],
                    source_fingerprint=fingerprint,
                    ingested_at_utc=ingested,
                    account_code=row["account_code"],
                    account_name=row["account_name"],
                    amount=_amount_to_decimal(row["amount"]),
                    currency=row["currency"],
                    counterparty=row.get("counterparty"),
                    reference=row.get("reference"),
                    ts=ts,
                    raw=row,
                )

    def health(self) -> AdapterHealth:
        gl_path = self.pack_dir / "gl_entries.json"
        sl_path = self.pack_dir / "sl_entries.json"
        if not gl_path.is_file() or not sl_path.is_file():
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"Missing seed file in {self.pack_dir}",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        """Hash of the column set we expect in each row."""
        cols = ",".join(
            sorted(
                [
                    "entry_id",
                    "account_code",
                    "account_name",
                    "amount",
                    "currency",
                    "counterparty",
                    "reference",
                    "timestamp",
                ]
            )
        )
        return hashlib.sha256(f"{_SCHEMA_VERSION}:{cols}".encode()).hexdigest()[:16]

    # --- Helpers --------------------------------------------------------------

    def _load(self, filename: str) -> list[dict]:
        path = self.pack_dir / filename
        if not path.is_file():
            return []
        # parse_float=Decimal so JSON numbers round-trip through Decimal cleanly.
        return json.loads(path.read_text(), parse_float=Decimal)

    def _parse_ts(self, raw: str) -> datetime:
        # Accepts ISO 8601 with 'Z' suffix or explicit offset.
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))

    def _fingerprint_row(self, row: dict) -> str:
        # Stable per-row schema fingerprint — keys only, not values.
        return hashlib.sha256(
            (_SCHEMA_VERSION + "|" + ",".join(sorted(row.keys()))).encode()
        ).hexdigest()[:16]
