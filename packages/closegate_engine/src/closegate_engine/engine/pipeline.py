"""Matcher pipeline. Composes matchers in priority order.

Order matters: exact → multi_to_one → fuzzy. The first matcher to produce a
proposal for a given GL claims it; remaining GLs and SLs flow to the next.
This ensures exact matches aren't swallowed by fuzzy and that multi-to-one
batch settlements aren't broken into singleton fuzzy matches.
"""

from __future__ import annotations

from decimal import Decimal

from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import Entry, EntryState, MatchProposal
from closegate_engine.engine.matchers.exact import ExactMatcher
from closegate_engine.engine.matchers.fuzzy import FuzzyMatcher
from closegate_engine.engine.matchers.multi_to_one import MultiToOneMatcher


def run_pipeline(
    gl_entries: list[Entry],
    sl_entries: list[Entry],
    spec: MatchingSpec,
    fx_eur_usd: Decimal = Decimal("1.10"),
) -> list[MatchProposal]:
    """Run the matcher pipeline; return all candidate proposals."""
    # Only consider entries that are still UNMATCHED.
    gl_pool = [e for e in gl_entries if e.state == EntryState.UNMATCHED]
    sl_pool = [e for e in sl_entries if e.state == EntryState.UNMATCHED]

    matchers = [ExactMatcher(), MultiToOneMatcher(), FuzzyMatcher()]
    all_proposals: list[MatchProposal] = []
    consumed_gl: set[str] = set()
    consumed_sl: set[str] = set()

    for matcher in matchers:
        # Filter pools to only what hasn't been claimed by a higher-priority matcher.
        gl_remaining = [e for e in gl_pool if e.entry_id not in consumed_gl]
        sl_remaining = [e for e in sl_pool if e.entry_id not in consumed_sl]
        proposals = matcher.candidates(gl_remaining, sl_remaining, spec, fx_eur_usd)
        for p in proposals:
            all_proposals.append(p)
            consumed_gl.add(p.gl_entry_id)
            consumed_sl.update(p.sl_entry_ids)

    return all_proposals
