"""Matcher protocol and shared helpers.

All amounts are Decimal end-to-end. FX conversion happens via Decimal math
to preserve precision; rounding to currency precision is a presentation
concern handled by the MCP layer at the boundary.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import Entry, MatchProposal


class Matcher(Protocol):
    """A matcher proposes candidate matches for unmatched GL entries.

    Matchers are stateless and consume only their inputs. The pipeline (in
    pipeline.py) coordinates them in priority order and ensures each SL entry
    is consumed by at most one match.
    """

    name: str

    def candidates(
        self,
        gl_entries: list[Entry],
        sl_entries: list[Entry],
        spec: MatchingSpec,
    ) -> list[MatchProposal]: ...


def to_usd(amount: Decimal, currency: str, fx_eur_usd: Decimal) -> Decimal:
    """Apply the configured fixed FX rate. EUR→USD; USD passes through.

    The fixed-rate assumption is documented in docs/02-data-and-persistence.md.
    A real system would integrate a daily FX feed.

    Returns a full-precision Decimal — round at the presentation boundary.
    """
    if currency == "USD":
        return amount
    if currency == "EUR":
        return amount * fx_eur_usd
    raise ValueError(f"Unsupported currency: {currency}")
