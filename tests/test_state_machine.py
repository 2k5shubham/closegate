"""State machine: legal vs illegal transitions for entries and matches."""

from __future__ import annotations

import pytest
from closegate_engine.domain.models import EntryState, MatchState
from closegate_engine.engine.state_machine import (
    can_entry_transition,
    can_match_transition,
)


@pytest.mark.parametrize(
    "src,tgt,expected",
    [
        (EntryState.UNMATCHED, EntryState.PROPOSED_MATCH, True),
        (EntryState.UNMATCHED, EntryState.EXCEPTION, True),
        (EntryState.UNMATCHED, EntryState.CONFIRMED, False),
        (EntryState.PROPOSED_MATCH, EntryState.CONFIRMED, True),
        (EntryState.PROPOSED_MATCH, EntryState.UNMATCHED, True),
        (EntryState.PROPOSED_MATCH, EntryState.EXCEPTION, True),
        (EntryState.CONFIRMED, EntryState.UNMATCHED, False),
        (EntryState.CONFIRMED, EntryState.PROPOSED_MATCH, False),
    ],
)
def test_entry_transitions(src: EntryState, tgt: EntryState, expected: bool):
    assert can_entry_transition(src, tgt) is expected


@pytest.mark.parametrize(
    "src,tgt,expected",
    [
        (MatchState.PROPOSED_MATCH, MatchState.CONFIRMED, True),
        (MatchState.PROPOSED_MATCH, MatchState.REJECTED, True),
        (MatchState.PROPOSED_MATCH, MatchState.EXCEPTION, True),
        (MatchState.CONFIRMED, MatchState.REJECTED, False),
        (MatchState.CONFIRMED, MatchState.PROPOSED_MATCH, False),
        (MatchState.REJECTED, MatchState.CONFIRMED, False),
    ],
)
def test_match_transitions(src: MatchState, tgt: MatchState, expected: bool):
    assert can_match_transition(src, tgt) is expected
