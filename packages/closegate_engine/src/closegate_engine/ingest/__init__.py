"""Ingestion adapters: turn external data sources into closegate Entry records.

closegate is deliberately not an ingestion platform (the integrations market
— Codat, Merge.dev, Rutter, Apideck, Knit — is well-funded). Our job is to
define a clean adapter contract, ship reference adapters for the highest-volume
sources, and let users wrap any aggregator behind the same contract.

Reference adapters shipped in M0.3:
  - `json_seed`        — reads the seed JSON packs (default for the demo)
  - `csv`              — generic CSV with column-mapping config
  - `bring_your_own`   — explicit escape hatch for custom Python yielders

Reference adapters scheduled in M3:
  - `stripe`, `plaid`, `mercury`, `quickbooks`, `netsuite`, `codat`, `merge`

Every entry an adapter yields carries provenance fields (`source_adapter`,
`source_id`, `source_fingerprint`, `ingested_at_utc`) so the audit trail can
answer "where did this row come from, and was the upstream schema the same as
today?" for any historical decision.
"""

from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    IngestionAdapter,
    Period,
    SourceKind,
)

__all__ = [
    "AdapterHealth",
    "IngestedEntry",
    "IngestionAdapter",
    "Period",
    "SourceKind",
]
