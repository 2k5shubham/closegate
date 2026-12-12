"""bring_your_own adapter: an explicit escape hatch.

When the user has a Python function that yields IngestedEntry directly — say,
they're calling an internal API that has no off-the-shelf adapter — they wrap
it in BringYourOwnAdapter to plug into the standard lifecycle (periods, health,
schema fingerprint) without writing a full Protocol implementation.

    def my_yielder(period):
        for row in my_internal_client.list(period.key):
            yield IngestedEntry(...)

    adapter = BringYourOwnAdapter(
        name="byo-internal-api",
        source_kind=SourceKind.GL,
        periods=[Period(key="2026-04", label="Apr 2026", start=..., end=...)],
        yielder=my_yielder,
        schema_fingerprint="my-internal-api/v3",
    )
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from datetime import datetime

from closegate_policy.clock import gate_now_utc

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)


class BringYourOwnAdapter:
    """A thin wrapper around a user-supplied yielder."""

    def __init__(
        self,
        *,
        name: str,
        source_kind: SourceKind,
        periods: list[Period],
        yielder: Callable[[Period], Iterator[IngestedEntry]],
        schema_fingerprint: str,
    ):
        if not name or not name.startswith("byo-"):
            raise ValueError(
                f"BringYourOwnAdapter.name must start with 'byo-' to make "
                f"provenance unambiguous; got {name!r}"
            )
        self.name = name
        self.source_kind = source_kind
        self._periods = list(periods)
        self._yielder = yielder
        self._fingerprint = schema_fingerprint

    def list_periods(self) -> list[Period]:
        return list(self._periods)

    def fetch_entries(
        self,
        period: Period,
        *,
        since: datetime | None = None,
    ) -> Iterator[IngestedEntry]:
        for entry in self._yielder(period):
            if since is not None and entry.ts is not None and entry.ts <= since:
                continue
            yield entry

    def health(self) -> AdapterHealth:
        return AdapterHealth(name=self.name, healthy=True, last_success_utc=gate_now_utc())

    def schema_fingerprint(self) -> str:
        # Hash the user-supplied label so the wire-format fingerprint is uniform.
        return hashlib.sha256(self._fingerprint.encode()).hexdigest()[:16]
