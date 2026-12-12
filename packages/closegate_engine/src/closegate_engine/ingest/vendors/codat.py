"""Codat unified-accounting adapter (scaffold; M3.4).

Codat is an accounting-integration aggregator: one API surfaces journal
entries, bank accounts, AP/AR, etc., normalized across QuickBooks, Xero,
NetSuite, Sage, FreeAgent, and ~20 other accounting platforms. The
trade-off vs. a direct vendor adapter is one schema to learn and one
credential to manage, at the cost of Codat-side rate limits and a
roughly day-stale sync from upstream platforms.

This adapter pulls **journal entries** via the Codat Accounting API and
yields them as ``GL``-side ``IngestedEntry`` records. For AP-specific
records (purchase orders, supplier invoices, bills) use the same client
with the AP endpoints — that wiring lives in the AP three-way-match
ingestion path, not here.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install codat-platform`` (or the lighter ``codat-accounting``
   package depending on which Codat product you license).
2. Provision a Codat application + company at https://codat.io and run
   the linking flow once to bind your customer's accounting platform.
3. Set ``CODAT_API_KEY`` in your secrets manager. Codat issues
   ``Basic`` auth tokens — they do NOT expire, so secret-rotation is
   on you.
4. Subclass and override ``fetch_entries``:

   .. code-block:: python

      from codatplatform import CodatPlatform
      class MyCodat(CodatAdapter):
          def fetch_entries(self, period, *, since=None):
              client = CodatPlatform(security={"auth_header": api_key})
              page = 1
              while True:
                  resp = client.journal_entries.list(
                      company_id=self.company_id,
                      query=(
                          f"postedOn>={period.start.isoformat()} "
                          f"&& postedOn<={period.end.isoformat()}"
                      ),
                      page=page, page_size=100,
                  )
                  for je in resp.journal_entries.results:
                      for line in je.journal_lines:
                          yield self._line_to_entry(je, line)
                  if page * 100 >= resp.journal_entries.total_results:
                      break
                  page += 1

5. Codat's query language is custom-string-syntax (``&&``, ``||``,
   ``contains``, etc.). The SDK does NOT validate it client-side —
   syntax errors come back as 400s.

Schema notes:

- Codat normalizes debits/credits into signed ``netAmount`` plus a
  ``movement`` enum (``debit | credit``). Adopters typically prefer the
  signed form: ``+net if movement=='debit' else -net``.
- ``modifiedDate`` is the audit-cycle timestamp; ``postedOn`` is the
  business posting date. closegate uses ``postedOn`` for ``ts``.
- Codat aggregates across many platforms — the ``platform`` field on
  the company tells you which one. Schema_fingerprint includes it so a
  customer migrating QuickBooks → Xero shows up as a schema change.

Rate limit: 200 req/min per Codat application across all companies;
exponential backoff on 429.

See the docs site: ``documentation/integrations/codat.md``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import datetime

from closegate_policy.clock import gate_now_utc

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)

_SCHEMA_VERSION = "codat/v1-2026-04"


class CodatAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "codat"
    source_kind = SourceKind.GL

    def __init__(
        self,
        *,
        company_id: str,
        platform: str = "qbo",
        api_key_env: str = "CODAT_API_KEY",
    ):
        self.company_id = company_id
        self.platform = platform
        self.api_key_env = api_key_env

    def list_periods(self) -> list[Period]:
        """Default: 13 most-recent calendar months."""
        from calendar import monthrange
        from datetime import date

        today = gate_now_utc().date()
        periods: list[Period] = []
        year, month = today.year, today.month
        for _ in range(13):
            start = date(year, month, 1)
            end = date(year, month, monthrange(year, month)[1])
            periods.append(
                Period(
                    key=f"{year:04d}-{month:02d}",
                    label=f"{start.strftime('%B %Y')}",
                    start=start,
                    end=end,
                )
            )
            month -= 1
            if month == 0:
                month = 12
                year -= 1
        return periods

    def fetch_entries(
        self,
        period: Period,
        *,
        since: datetime | None = None,
    ) -> Iterator[IngestedEntry]:
        raise NotImplementedError(
            "CodatAdapter.fetch_entries is a scaffold. Subclass and wire via "
            "the codat-platform SDK — see the module docstring or "
            "documentation/integrations/codat.md."
        )

    def health(self) -> AdapterHealth:
        import os

        if not os.environ.get(self.api_key_env):
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"{self.api_key_env} not set in environment",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.company_id}:{self.platform}".encode()
        ).hexdigest()[:16]
