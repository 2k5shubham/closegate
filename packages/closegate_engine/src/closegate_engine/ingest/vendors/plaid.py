"""Plaid bank-transaction adapter (scaffold; M3.4 alpha).

Pulls bank transactions across the buyer's connected accounts via the
Plaid Transactions API. Yields ``BANK``-side ``IngestedEntry`` records
suitable for reconciliation against the GL cash account.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install plaid-python`` and create a development / production
   tier app at https://dashboard.plaid.com (sandbox tier is free and
   sufficient for the closegate dev loop).
2. Set ``PLAID_CLIENT_ID`` + ``PLAID_SECRET`` in your secrets manager.
3. Persist the per-bank ``access_token`` you got from Link's
   exchangePublicToken handshake — closegate does NOT manage the OAuth
   flow (Link is a frontend concern).
4. Subclass and override ``fetch_entries``:

   .. code-block:: python

      from plaid.api import plaid_api
      from plaid.model.transactions_sync_request import TransactionsSyncRequest

      class MyPlaid(PlaidAdapter):
          def fetch_entries(self, period, *, since=None):
              cursor = self._read_cursor()  # adopter-persisted
              req = TransactionsSyncRequest(access_token=self.access_token,
                                            cursor=cursor)
              resp = self.client.transactions_sync(req)
              for txn in resp.added:
                  yield self._txn_to_entry(txn)
              self._write_cursor(resp.next_cursor)

5. Use ``transactions_sync`` (delta-based; rebuilds itself on cursor
   loss) rather than ``transactions_get`` (offset-based; deprecated in
   newer Plaid SDKs).

Webhook augmentation: register a ``TRANSACTIONS_SYNC_UPDATES_AVAILABLE``
webhook endpoint and trigger ``fetch_entries`` from the handler — that
gives you near-realtime ingestion. closegate's outbox + idempotency
primitives keep this safe under retry.

Schema notes:

- Plaid amounts are positive for debits-from-account (money out) and
  negative for credits-to-account (money in). Inverted vs. the typical
  GL convention; the adopter chooses how to flip.
- ``iso_currency_code`` is authoritative; ``unofficial_currency_code``
  appears for crypto / non-fiat and should be routed through the
  closegate crypto registry.
- ``pending`` transactions get a different ``transaction_id`` than the
  same transaction once posted — adopters dedupe on the
  ``pending_transaction_id`` cross-reference.

See the docs site: ``documentation/integrations/plaid.md``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from closegate_policy.clock import gate_now_utc

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    Period,
    SourceKind,
)


_SCHEMA_VERSION = "plaid/v1-2026-04"


class PlaidAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "plaid"
    source_kind = SourceKind.BANK

    def __init__(
        self,
        *,
        access_token: str,
        institution_id: str,
        ledger_account_code: str = "1120",  # default: Operating Bank
        client_id_env: str = "PLAID_CLIENT_ID",
        secret_env: str = "PLAID_SECRET",
    ):
        self.access_token = access_token
        self.institution_id = institution_id
        self.ledger_account_code = ledger_account_code
        self.client_id_env = client_id_env
        self.secret_env = secret_env

    def list_periods(self) -> list[Period]:
        """Default: most recent 13 fiscal months."""
        from datetime import date
        from calendar import monthrange

        today = gate_now_utc().date()
        periods: list[Period] = []
        year, month = today.year, today.month
        for _ in range(13):
            start = date(year, month, 1)
            end = date(year, month, monthrange(year, month)[1])
            periods.append(Period(
                key=f"{year:04d}-{month:02d}",
                label=f"{start.strftime('%B %Y')}",
                start=start,
                end=end,
            ))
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
            "PlaidAdapter.fetch_entries is a scaffold. Subclass and wire to "
            "the `plaid-python` package via transactions_sync — see the module "
            "docstring or documentation/integrations/plaid.md."
        )

    def health(self) -> AdapterHealth:
        import os

        missing = [
            env for env in (self.client_id_env, self.secret_env)
            if not os.environ.get(env)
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
            f"{_SCHEMA_VERSION}:{self.institution_id}:{self.ledger_account_code}".encode()
        ).hexdigest()[:16]
