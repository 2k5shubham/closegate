"""Merge.dev unified-accounting adapter (scaffold; M3.4).

Merge.dev is Codat's main competitor in the accounting-aggregator
category, plus broader category coverage (HRIS, CRM, ATS, ticketing).
For closegate, we only consume the **Accounting** category — journal
entries on the GL side; supplier invoices, purchase orders, and
payments belong on the AP three-way-match path, not here.

Trade-off vs. direct vendors is the same as Codat: one credential, one
schema, slightly stale data, aggregator-side rate limits. Pick Merge if
your stack already uses it for HRIS/CRM and you want one vendor on the
PO; pick Codat if you only need accounting and want the slightly more
mature accounting-specific endpoints.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install MergePythonSDK`` (or use the lighter
   ``merge.client`` REST wrapper).
2. Create a Merge organization + Linked Account at
   https://app.merge.dev. Run the Magic Link / Embedded Link flow once
   to bind your customer's accounting platform; persist the
   ``account_token`` (per-customer; per-linked-account).
3. Set ``MERGE_API_KEY`` (your Merge production key) and
   ``MERGE_ACCOUNT_TOKEN`` (the per-customer linked-account token).
4. Subclass and override ``fetch_entries``:

   .. code-block:: python

      from MergePythonSDK.accounting.api.journal_entries_api import (
          JournalEntriesApi,
      )
      class MyMerge(MergeAdapter):
          def fetch_entries(self, period, *, since=None):
              api = JournalEntriesApi(self._merge_client())
              cursor = None
              while True:
                  resp = api.journal_entries_list(
                      transaction_date_after=period.start,
                      transaction_date_before=period.end,
                      cursor=cursor,
                      page_size=100,
                      expand=["company", "applied_payments", "lines"],
                  )
                  for je in resp.results:
                      for line in je.lines:
                          yield self._line_to_entry(je, line)
                  if not resp.next:
                      break
                  cursor = resp.next

5. Merge uses cursor-based pagination, not page numbers; do NOT
   accumulate cursors across periods — they're per-query.

Schema notes:

- Merge's ``JournalLine`` carries ``net_amount`` as a signed Decimal
  string. Debits are positive, credits negative — already in the
  signed-amount shape closegate uses, no transformation needed.
- ``modified_at`` is the Merge-side audit timestamp; ``remote_updated_at``
  is the upstream platform timestamp. Use ``transaction_date`` for ``ts``.
- The ``integration`` field on the linked account tells you which
  upstream platform — schema_fingerprint includes it so a customer
  migrating between platforms shows up as a schema change.

Rate limit: 90 req/min per Merge org across all linked accounts on the
free tier; 300 req/min on Launch+. SDK does NOT retry by default;
adopters should wrap with ``tenacity`` or similar.

See the docs site: ``documentation/integrations/merge.md``.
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

_SCHEMA_VERSION = "merge/v1-2026-04"


class MergeAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "merge"
    source_kind = SourceKind.GL

    def __init__(
        self,
        *,
        linked_account_id: str,
        integration: str = "quickbooks",
        api_key_env: str = "MERGE_API_KEY",
        account_token_env: str = "MERGE_ACCOUNT_TOKEN",
    ):
        self.linked_account_id = linked_account_id
        self.integration = integration
        self.api_key_env = api_key_env
        self.account_token_env = account_token_env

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
            "MergeAdapter.fetch_entries is a scaffold. Subclass and wire via "
            "the MergePythonSDK — see the module docstring or "
            "documentation/integrations/merge.md."
        )

    def health(self) -> AdapterHealth:
        import os

        missing = [
            env for env in (self.api_key_env, self.account_token_env) if not os.environ.get(env)
        ]
        if missing:
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"missing env vars: {missing}",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.linked_account_id}:{self.integration}".encode()
        ).hexdigest()[:16]
