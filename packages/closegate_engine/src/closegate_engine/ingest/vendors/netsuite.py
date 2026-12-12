"""NetSuite SuiteTalk REST GL adapter (scaffold; M3.4 alpha).

NetSuite is the mid-market US ERP default. This adapter pulls
JournalEntry + AccountingTransaction records via SuiteTalk REST and
yields them as ``GL``-side ``IngestedEntry`` records.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install netsuitesdk`` (community) or roll a thin client over
   ``requests`` + ``oauthlib`` against SuiteTalk REST. Note: NetSuite
   has THREE APIs (SuiteTalk SOAP, SuiteTalk REST, SuiteScript +
   RESTlets); pick REST for greenfield work.
2. Create an integration record in NetSuite with **TBA** (Token-Based
   Authentication) enabled. You'll get four secrets:
   ``ACCOUNT_ID``, ``CONSUMER_KEY``, ``CONSUMER_SECRET``,
   ``TOKEN_ID``, ``TOKEN_SECRET``. Store all five in your secrets
   manager; closegate does NOT manage TBA rotation.
3. Create a saved search (or SuiteQL query) for the JournalEntry
   shape your team uses; reference the saved-search internalId from
   ``self.saved_search_id``.
4. Subclass and override ``fetch_entries``:

   .. code-block:: python

      from netsuitesdk import NetSuiteConnection
      class MyNetSuite(NetSuiteAdapter):
          def fetch_entries(self, period, *, since=None):
              ns = NetSuiteConnection(account=self.account_id, ...)
              for je in ns.journal_entries.get_all_generator(
                  filters=[("trandate", "within", period.start, period.end)],
              ):
                  for line in je["lineList"]["line"]:
                      yield self._line_to_entry(je, line)

5. NetSuite is multi-subsidiary by default — each JE carries a
   ``subsidiary`` field that maps to your ``entity_id``. closegate's
   per-entity timezone + calendar policy uses this directly.

Schema notes:

- NetSuite amounts are signed Decimals (debit positive in some saved
  searches, credit positive in others — check yours).
- ``trandate`` is the business posting date. ``createdDate`` is the
  audit-cycle entry timestamp.
- The ``periodId`` field maps to NetSuite accounting periods, which
  may not align with calendar months — this is why the
  :meth:`list_periods` default is overridable.

Rate limit: SuiteTalk REST is ~5 req/sec per account; 2-hour governance
limit on long-running scripts. Plan for incremental rather than
full-period fetches.

See the docs site: ``documentation/integrations/netsuite.md``.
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

_SCHEMA_VERSION = "netsuite/rest-2026-04"


class NetSuiteAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "netsuite"
    source_kind = SourceKind.GL

    def __init__(
        self,
        *,
        account_id: str,
        saved_search_id: str | None = None,
        subsidiary_id: str | None = None,
        consumer_key_env: str = "NS_CONSUMER_KEY",
        consumer_secret_env: str = "NS_CONSUMER_SECRET",
        token_id_env: str = "NS_TOKEN_ID",
        token_secret_env: str = "NS_TOKEN_SECRET",
    ):
        self.account_id = account_id
        self.saved_search_id = saved_search_id
        self.subsidiary_id = subsidiary_id
        self.consumer_key_env = consumer_key_env
        self.consumer_secret_env = consumer_secret_env
        self.token_id_env = token_id_env
        self.token_secret_env = token_secret_env

    def list_periods(self) -> list[Period]:
        """Default: 13 most-recent calendar months. Override for NetSuite-defined fiscal periods."""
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
            "NetSuiteAdapter.fetch_entries is a scaffold. Subclass and "
            "wire via netsuitesdk (or your own SuiteTalk REST client) — "
            "see the module docstring or "
            "documentation/integrations/netsuite.md."
        )

    def health(self) -> AdapterHealth:
        import os

        missing = [
            env
            for env in (
                self.consumer_key_env,
                self.consumer_secret_env,
                self.token_id_env,
                self.token_secret_env,
            )
            if not os.environ.get(env)
        ]
        if missing:
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"missing TBA env vars: {missing}",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.account_id}:"
            f"{self.saved_search_id or ''}:{self.subsidiary_id or ''}".encode()
        ).hexdigest()[:16]
