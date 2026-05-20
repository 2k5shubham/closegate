"""Vendor-specific ingestion adapter scaffolds (M3.4).

Each adapter is a **scaffold** — it implements the
:class:`closegate_engine.ingest.base.IngestionAdapter` Protocol with
production-ready ``name``, ``source_kind``, ``health``, ``list_periods``,
and ``schema_fingerprint``, but ``fetch_entries`` raises
``NotImplementedError`` with a pointer to the per-vendor docs page that
explains how to wire the actual API call.

Why scaffolds, not full implementations: every closegate adopter needs
to wire their own credentials, choose their pagination cadence, decide
which ledger / accounts to ingest, and handle their specific fiscal
calendar. Shipping the **shape** (Protocol-conformant) with **clear
extension points** (the body of ``fetch_entries``) is what turns a 1-day
adopter task into a 1-hour adopter task.

Vendors covered:

| Vendor | Source kind | Pattern |
|---|---|---|
| ``stripe`` | SUBLEDGER (payments) | Reporting API — list_periods over fiscal months |
| ``plaid`` | BANK | Transactions API — webhook-augmented incremental fetch |
| ``mercury`` | BANK | Transactions API — popular with US SaaS startups |
| ``quickbooks`` | GL | OAuth 2 + JournalEntry endpoint — most-deployed US GL |
| ``netsuite`` | GL | SuiteTalk REST + saved search; mid-market default |
| ``codat`` | GL | Unified-accounting aggregator; one API across QBO/Xero/NS/Sage |
| ``merge`` | GL | Unified-accounting aggregator; same shape, broader category coverage |

Adopters extend by subclassing or by copying-and-modifying — the
Protocol contract is what's stable.
"""

from closegate_engine.ingest.vendors.codat import CodatAdapter
from closegate_engine.ingest.vendors.mercury import MercuryAdapter
from closegate_engine.ingest.vendors.merge import MergeAdapter
from closegate_engine.ingest.vendors.netsuite import NetSuiteAdapter
from closegate_engine.ingest.vendors.plaid import PlaidAdapter
from closegate_engine.ingest.vendors.quickbooks import QuickBooksAdapter
from closegate_engine.ingest.vendors.stripe import StripeAdapter

__all__ = [
    "CodatAdapter",
    "MercuryAdapter",
    "MergeAdapter",
    "NetSuiteAdapter",
    "PlaidAdapter",
    "QuickBooksAdapter",
    "StripeAdapter",
]
