"""Stripe ingestion adapter (scaffold; M3.4 alpha).

Pulls payments / refunds / payouts from the Stripe Reporting API and
yields them as ``IngestedEntry`` records on the **subledger** side
(SL). Pair with the bank adapter (Mercury / Plaid / direct SFTP) on
the GL side to reconcile Stripe gross → bank deposit.

Wiring (adopter task — replace ``fetch_entries``):

1. ``pip install stripe`` and create a restricted-scope read key
   (``rak_live_*``) at https://dashboard.stripe.com/apikeys.
2. Set ``STRIPE_API_KEY`` in your secrets manager (NOT in ``.env``).
3. Subclass :class:`StripeAdapter` and override ``fetch_entries``:

   .. code-block:: python

      import stripe
      class MyStripe(StripeAdapter):
          def fetch_entries(self, period, *, since=None):
              stripe.api_key = os.environ["STRIPE_API_KEY"]
              starting_after = None
              while True:
                  page = stripe.Charge.list(
                      created={"gte": int(period.start.timestamp()),
                                "lt":  int(period.end.timestamp())},
                      limit=100,
                      starting_after=starting_after,
                      expand=["data.balance_transaction"],
                  )
                  for charge in page.auto_paging_iter():
                      yield self._charge_to_entry(charge)

4. The dedicated ``stripe`` PyPI package handles pagination, retry, and
   idempotency keys; do NOT roll your own.

Schema notes:

- Stripe amounts are integers in the currency's smallest unit (cents).
  Convert to Decimal via ``Decimal(amount) / Decimal(100)`` for USD;
  consult ``stripe.charges`` for zero-decimal currencies (JPY).
- ``balance_transaction.fee`` and ``balance_transaction.net`` are how
  you reconcile gross → bank-deposit (the fee is the gap).
- ``payouts`` arrive separately; the ``arrival_date`` is the bank-side
  posting date, not the underlying-charge date.

Rate limits: 100 reads/sec on live keys, lower on test keys. Cache
the schema fingerprint per process to avoid recomputing per row.

See the docs site: ``documentation/integrations/stripe.md``.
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

_SCHEMA_VERSION = "stripe/v1-2026-04"  # bump when Stripe API version is pinned-up


class StripeAdapter:
    """Scaffold — implements the Protocol shape; adopter wires fetch."""

    name = "stripe"
    source_kind = SourceKind.SUBLEDGER

    def __init__(
        self,
        *,
        account_id: str,
        api_key_env: str = "STRIPE_API_KEY",
        ledger_account_code: str = "1110",  # default: Stripe Receivable
        currency_default: str = "USD",
    ):
        self.account_id = account_id
        self.api_key_env = api_key_env
        self.ledger_account_code = ledger_account_code
        self.currency_default = currency_default

    # --- Lifecycle ----------------------------------------------------------

    def list_periods(self) -> list[Period]:
        """Default: most recent 13 fiscal months. Override for custom calendars."""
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
        """Yield Stripe charges as IngestedEntry. SCAFFOLD — adopter implements."""
        raise NotImplementedError(
            "StripeAdapter.fetch_entries is a scaffold. Subclass and wire to "
            "the `stripe` PyPI package — see the module docstring or "
            "documentation/integrations/stripe.md for the canonical pattern."
        )

    def health(self) -> AdapterHealth:
        """Stub health — unconfigured adapters report unhealthy."""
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
            f"{_SCHEMA_VERSION}:{self.account_id}:{self.ledger_account_code}".encode()
        ).hexdigest()[:16]
