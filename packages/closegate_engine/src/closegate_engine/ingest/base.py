"""The IngestionAdapter contract.

A single Protocol every connector implements (CSV file, Stripe API, NetSuite
SuiteTalk, etc.). Lifecycle:

    adapter = StripeAdapter(api_key=..., account_id=...)
    for period in adapter.list_periods():
        for entry in adapter.fetch_entries(period, since=last_sync):
            persist(entry)
    health = adapter.health()  # surfaced on the UI dashboard

The provenance envelope (`source_adapter`, `source_id`, `source_fingerprint`,
`ingested_at_utc`) is mandatory on every yielded entry so the audit trail can
answer "where did this row come from, and was the upstream schema the same as
today" for any historical gate decision.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal, Protocol, runtime_checkable


class SourceKind(str, Enum):
    """What kind of data this adapter produces."""

    GL = "GL"                # General ledger entries
    SUBLEDGER = "SUBLEDGER"  # Subledger entries (AR, AP, etc.)
    BANK = "BANK"            # Bank statement lines
    INVOICE = "INVOICE"      # AP/AR invoices
    EXPENSE = "EXPENSE"      # T&E expenses
    PAYROLL = "PAYROLL"      # Payroll runs
    TAX = "TAX"              # Sales tax returns / nexus data


@dataclass(frozen=True)
class Period:
    """A discrete period an adapter can list and fetch from.

    For accounting sources this is typically a fiscal month; for bank feeds
    it might be a daily statement. `key` is the canonical machine identifier
    (e.g. '2026-04', '2026-W19', '2026-04-30'); `label` is human-readable.
    """

    key: str
    label: str
    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"Period end {self.end} cannot precede start {self.start}")


@dataclass(frozen=True)
class IngestedEntry:
    """One entry as it arrives from an external source.

    Distinct from the persisted `domain.models.Entry` so adapters can yield
    raw provenance metadata without coupling to engine internals. The store
    layer normalizes IngestedEntry → Entry on insert.

    Monetary amounts are Decimal — adapters that read external float-based
    APIs MUST coerce via str() before constructing Decimal (never Decimal(float)).
    """

    # Identity & source
    side: Literal["GL", "SL"]
    entry_id: str
    source_adapter: str
    source_id: str            # the upstream's primary key (txn id, invoice no., etc.)
    source_fingerprint: str   # hash of the upstream record's schema-relevant fields
    ingested_at_utc: datetime

    # Accounting fields
    account_code: str
    account_name: str
    amount: Decimal
    currency: str
    counterparty: str | None = None
    reference: str | None = None
    ts: datetime | None = None  # business timestamp (transaction time)

    # Optional jurisdictional context (which entity owns this entry)
    entity_id: str | None = None

    # Free-form raw payload for auditors who need to see what came off the wire.
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AdapterHealth:
    """Operational status surfaced on the KPI dashboard.

    `healthy=False` adapters must explain `reason` and any `last_success_utc`
    timestamp; the UI uses these to drive a red-banner alert when a feed is
    stale or broken.
    """

    name: str
    healthy: bool
    reason: str | None = None
    last_success_utc: datetime | None = None
    items_pending: int | None = None


@runtime_checkable
class IngestionAdapter(Protocol):
    """Every connector closegate uses implements this Protocol.

    Implementations are stateless beyond their own configuration — no
    connection should outlive a single fetch_entries call. Concurrency
    safety is the engine's responsibility (see closegate_policy.locks).
    """

    name: str
    source_kind: SourceKind

    def list_periods(self) -> list[Period]:
        """Periods available for fetch. Most-recent-first by convention."""
        ...

    def fetch_entries(
        self,
        period: Period,
        *,
        since: datetime | None = None,
    ) -> Iterator[IngestedEntry]:
        """Yield entries for the given period.

        `since` is the UTC instant of the last successful fetch — adapters
        should yield only entries with `ts > since` if the source supports
        incremental fetch. If the source is batch-only (CSV file), the
        adapter yields everything and the engine deduplicates by source_id.
        """
        ...

    def health(self) -> AdapterHealth:
        """Operational status for the dashboard."""
        ...

    def schema_fingerprint(self) -> str:
        """A hash of the adapter's expected upstream schema.

        Detects upstream schema drift — when an ERP adds a column or renames
        a field, this fingerprint changes and closegate refuses to ingest
        until a human reviews. Audit-relevant.
        """
        ...
