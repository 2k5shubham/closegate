"""State transitions for entries and matches.

Entries:
  UNMATCHED      → PROPOSED_MATCH    on propose
  PROPOSED_MATCH → CONFIRMED         on confirm
  PROPOSED_MATCH → UNMATCHED         on reject (or → EXCEPTION if aged)
  UNMATCHED      → EXCEPTION         on age (>5 business days)

Matches:
  PROPOSED_MATCH → CONFIRMED         on confirm
  PROPOSED_MATCH → REJECTED          on reject
"""

from __future__ import annotations

from closegate_engine.domain.models import EntryState, MatchState

ENTRY_TRANSITIONS: dict[EntryState, set[EntryState]] = {
    EntryState.UNMATCHED: {EntryState.PROPOSED_MATCH, EntryState.EXCEPTION},
    EntryState.PROPOSED_MATCH: {EntryState.CONFIRMED, EntryState.UNMATCHED, EntryState.EXCEPTION},
    EntryState.CONFIRMED: set(),
    EntryState.EXCEPTION: {EntryState.PROPOSED_MATCH, EntryState.CONFIRMED},
}

MATCH_TRANSITIONS: dict[MatchState, set[MatchState]] = {
    MatchState.PROPOSED_MATCH: {MatchState.CONFIRMED, MatchState.REJECTED, MatchState.EXCEPTION},
    MatchState.CONFIRMED: set(),
    MatchState.REJECTED: set(),
    MatchState.EXCEPTION: set(),
}


def can_entry_transition(current: EntryState, target: EntryState) -> bool:
    return target in ENTRY_TRANSITIONS.get(current, set())


def can_match_transition(current: MatchState, target: MatchState) -> bool:
    return target in MATCH_TRANSITIONS.get(current, set())
