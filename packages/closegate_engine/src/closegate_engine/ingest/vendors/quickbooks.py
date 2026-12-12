"""QuickBooks Online journal-entry adapter (scaffold; M3.4 alpha).

QuickBooks Online is the most-deployed US small-and-mid-market GL.
This adapter pulls JournalEntry records via the QBO Accounting API
and yields them as ``GL``-side ``IngestedEntry`` records.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install python-quickbooks`` (or the official
   ``intuit-oauth`` + ``requests`` combo).
2. Register an Intuit Developer app at https://developer.intuit.com,
   complete the OAuth 2.0 flow once, and persist the
   ``access_token`` + ``refresh_token`` (refresh tokens rotate every
   100 days; closegate does NOT manage the refresh — wrap it in your
   secrets manager).
3. Set the QBO ``realmId`` (a.k.a. company ID) and environment
   (``sandbox`` vs ``production``).
4. Subclass and override ``fetch_entries``:

   .. code-block:: python

      from quickbooks import QuickBooks
      from quickbooks.objects.journalentry import JournalEntry

      class MyQBO(QuickBooksAdapter):
          def fetch_entries(self, period, *, since=None):
              client = QuickBooks(
                  auth_client=self._auth_client(),
                  refresh_token=self._refresh_token(),
                  company_id=self.realm_id,
              )
              query = (
                  f"SELECT * FROM JournalEntry "
                  f"WHERE TxnDate >= '{period.start}' "
                  f"AND TxnDate <= '{period.end}'"
              )
              for je in JournalEntry.query(query, qb=client):
                  for line in je.Line:
                      yield self._line_to_entry(je, line)

5. The QBO Query Language (QBQL) is REST-flavored SQL — paginate via
   ``STARTPOSITION`` + ``MAXRESULTS`` (max 1000 per page).

Schema notes:

- JournalEntry.Line carries both debits and credits as positive
  Decimals with ``PostingType`` = ``Debit | Credit``. Adopters
  normalize to signed amount via ``+amt if Debit else -amt``.
- ``TxnDate`` is the business posting date; ``MetaData.LastUpdatedTime``
  is the audit-cycle timestamp. closegate uses the latter for the
  ``ingested_at_utc`` provenance field.
- QBO is multi-currency: every line carries ``CurrencyRef``. If your
  realm is single-currency, this field is omitted from API responses.

Rate limit: 500 req/min per realm; the SDK handles backoff.

See the docs site: ``documentation/integrations/quickbooks.md``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import datetime
from typing import Literal

from closegate_policy.clock import gate_now_utc

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)

_SCHEMA_VERSION = "qbo/v3-2026-04"


class QuickBooksAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "quickbooks"
    source_kind = SourceKind.GL

    def __init__(
        self,
        *,
        realm_id: str,
        environment: Literal["sandbox", "production"] = "production",
        access_token_env: str = "QBO_ACCESS_TOKEN",
        refresh_token_env: str = "QBO_REFRESH_TOKEN",
    ):
        self.realm_id = realm_id
        self.environment = environment
        self.access_token_env = access_token_env
        self.refresh_token_env = refresh_token_env

    def list_periods(self) -> list[Period]:
        """Default: 13 most-recent calendar months. Override for non-Gregorian fiscal years."""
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
            "QuickBooksAdapter.fetch_entries is a scaffold. Subclass and "
            "wire via the python-quickbooks SDK — see the module docstring "
            "or documentation/integrations/quickbooks.md."
        )

    def health(self) -> AdapterHealth:
        import os

        missing = [
            env
            for env in (self.access_token_env, self.refresh_token_env)
            if not os.environ.get(env)
        ]
        if missing:
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"missing OAuth env vars: {missing}",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.realm_id}:{self.environment}".encode()
        ).hexdigest()[:16]
