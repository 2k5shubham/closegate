"""Exact matcher: same (account_code, currency, amount, reference). $0 tolerance.

Decimal-equality on amount is used as the index key. Decimal preserves
trailing zeros, but the cents-level inputs are normalized via quantize to
2dp so 21196.16 and 21196.160 hash and compare identically.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import Entry, MatchProposal, MatchType
from closegate_engine.engine.matchers.base import to_usd

_TWO_DP = Decimal("0.01")


def _key_amount(amount: Decimal) -> Decimal:
    """Normalize an amount for exact-equality indexing (2dp, banker's)."""
    return amount.quantize(_TWO_DP, rounding=ROUND_HALF_EVEN)


class ExactMatcher:
    name = "exact_match"

    def candidates(
        self,
        gl_entries: list[Entry],
        sl_entries: list[Entry],
        spec: MatchingSpec,
        fx_eur_usd: Decimal = Decimal("1.10"),
    ) -> list[MatchProposal]:
        sl_index: dict[tuple, list[Entry]] = {}
        for sl in sl_entries:
            key = (sl.account_code, sl.currency, _key_amount(sl.amount), sl.reference)
            sl_index.setdefault(key, []).append(sl)

        proposals: list[MatchProposal] = []
        consumed_sl: set[str] = set()
        for gl in gl_entries:
            key = (gl.account_code, gl.currency, _key_amount(gl.amount), gl.reference)
            for sl in sl_index.get(key, []):
                if sl.entry_id in consumed_sl:
                    continue
                proposals.append(
                    MatchProposal(
                        gl_entry_id=gl.entry_id,
                        sl_entry_ids=[sl.entry_id],
                        match_type=MatchType.EXACT,
                        amount_usd=to_usd(gl.amount, gl.currency, fx_eur_usd),
                        amount_diff=Decimal(0),
                        confidence=Decimal(1),
                    )
                )
                consumed_sl.add(sl.entry_id)
                break  # One SL per GL is enough for exact.
        return proposals
