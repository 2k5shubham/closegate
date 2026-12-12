"""Mercury bank-transaction adapter (scaffold; M3.4 alpha).

Mercury is the default operating-bank choice for US YC / Series-A SaaS
startups — the closegate ICP. This adapter pulls per-account
transactions via Mercury's REST API.

Wiring (adopter task — replace ``fetch_entries``):

1. Generate a read-only API token at https://mercury.com/settings/tokens
   (scope: ``read:transactions``).
2. Store the token in your secrets manager as ``MERCURY_API_TOKEN``.
3. Subclass and override ``fetch_entries``:

   .. code-block:: python

      import httpx

      class MyMercury(MercuryAdapter):
          def fetch_entries(self, period, *, since=None):
              with httpx.Client(
                  base_url="https://backend.mercury.com/api/v1",
                  headers={"Authorization": f"Bearer {self._token()}"},
              ) as client:
                  offset = 0
                  while True:
                      r = client.get(
                          f"/account/{self.account_id}/transactions",
                          params={"limit": 500, "offset": offset,
                                  "start": period.start.isoformat(),
                                  "end":   period.end.isoformat()},
                      )
                      r.raise_for_status()
                      txns = r.json()["transactions"]
                      if not txns:
                          break
                      for txn in txns:
                          yield self._txn_to_entry(txn)
                      offset += len(txns)

4. Mercury's API is offset-paginated; closegate's idempotency primitive
   (``(adapter, source_id)``) deduplicates re-fetches across periods.

Schema notes:

- Mercury amounts are signed Decimals (negative = debit / money out).
- ``postedAt`` is the bank-side posting date; ``createdAt`` is when the
  transaction first appeared (pending). Use ``postedAt`` for GL
  reconciliation.
- ``counterpartyId`` is stable across recurring vendors — useful for
  vendor-master joins.

See the docs site: ``documentation/integrations/mercury.md``.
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

_SCHEMA_VERSION = "mercury/v1-2026-04"


class MercuryAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "mercury"
    source_kind = SourceKind.BANK

    def __init__(
        self,
        *,
        account_id: str,
        ledger_account_code: str = "1120",
        api_token_env: str = "MERCURY_API_TOKEN",
    ):
        self.account_id = account_id
        self.ledger_account_code = ledger_account_code
        self.api_token_env = api_token_env

    def list_periods(self) -> list[Period]:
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
            "MercuryAdapter.fetch_entries is a scaffold. Subclass and wire "
            "via httpx — see the module docstring or "
            "documentation/integrations/mercury.md."
        )

    def health(self) -> AdapterHealth:
        import os

        if not os.environ.get(self.api_token_env):
            return AdapterHealth(
                name=self.name,
                healthy=False,
                reason=f"{self.api_token_env} not set in environment",
            )
        return AdapterHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.account_id}:{self.ledger_account_code}".encode()
        ).hexdigest()[:16]
