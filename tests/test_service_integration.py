"""End-to-end service tests.

These exercise the full path: connection → policy gate → audit row → state
transition, all in one transaction. They catch any regression where the gate
runs but the audit row or state write doesn't, or vice versa.
"""

from __future__ import annotations

import pytest
from closegate_engine.domain.errors import PolicyViolation
from closegate_engine.domain.models import (
    Actor,
    ActorKind,
    EntryState,
    MatchState,
)
from closegate_engine.engine.service import ReconciliationService


def _engine_actor():
    return Actor(id="engine:v1", kind=ActorKind.ENGINE, display_name="Engine v1")


def _human(actor_id="human:demo"):
    return Actor(id=actor_id, kind=ActorKind.HUMAN, display_name="Demo Human")


def _llm(actor_id="llm:sess-1"):
    return Actor(id=actor_id, kind=ActorKind.LLM, display_name="LLM Session")


def test_run_recon_pass_persists_proposals_and_audits(service: ReconciliationService):
    result = service.run_recon_pass(_engine_actor())
    assert len(result.matches_proposed) > 0

    # Each proposal generated a MATCH_PROPOSED audit event.
    proposed_ids = {m.id for m in result.matches_proposed}
    audit = service.get_audit_trail(event_type="MATCH_PROPOSED", limit=500)
    audit_match_ids = {e.match_id for e in audit if e.match_id in proposed_ids}
    assert audit_match_ids == proposed_ids


def test_run_recon_pass_auto_confirms_only_small_exact(service: ReconciliationService):
    result = service.run_recon_pass(_engine_actor())
    for m in result.auto_confirmed:
        assert m.match_type.value == "exact_match"
        assert m.amount_usd <= service.policy.cap


def test_run_recon_pass_does_not_auto_confirm_account_1030(service: ReconciliationService):
    """Even small exact matches on account 1030 must be RequireHumanApproval."""
    result = service.run_recon_pass(_engine_actor())
    for m in result.auto_confirmed:
        # account_codes_for_match touches the DB; we can fetch via service.
        # Use a single connection to verify accounts.
        from closegate_engine.store import db as dbmod

        cx = dbmod.connect(service.settings.db_path)
        try:
            assert "1030" not in service._account_codes_for_match(cx, m)
        finally:
            cx.close()


def test_confirm_blocked_by_sod_writes_violation(service: ReconciliationService):
    """The proposer cannot confirm: violation, audit row, no state change."""
    result = service.run_recon_pass(_engine_actor())
    # Find a proposal that wasn't auto-confirmed — engine_v1 is the proposer there.
    pending = [m for m in result.matches_proposed if m.state == MatchState.PROPOSED_MATCH]
    target = pending[0]

    with pytest.raises(PolicyViolation) as exc:
        service.confirm_match(target.id, _engine_actor())
    assert "SOD_SAME_ACTOR" in str(exc.value)

    # State unchanged.
    fresh = service.get_match(target.id)
    assert fresh.state == MatchState.PROPOSED_MATCH

    # Audit row written.
    audit = service.get_audit_trail(match_id=target.id, event_type="POLICY_VIOLATION")
    assert any(a.payload_json and a.payload_json.get("reason") == "SOD_SAME_ACTOR" for a in audit)


def test_human_confirm_below_threshold_succeeds(service: ReconciliationService):
    result = service.run_recon_pass(_engine_actor())
    pending = [
        m
        for m in result.matches_proposed
        if m.state == MatchState.PROPOSED_MATCH and m.amount_usd <= service.policy.cap
    ]
    if not pending:
        pytest.skip("No sub-threshold pending matches in seed (dataset-dependent)")
    target = pending[0]
    confirmed = service.confirm_match(target.id, _human(), rationale=None)
    assert confirmed.state == MatchState.CONFIRMED


def test_human_confirm_above_threshold_requires_rationale(service: ReconciliationService):
    result = service.run_recon_pass(_engine_actor())
    pending = [
        m
        for m in result.matches_proposed
        if m.state == MatchState.PROPOSED_MATCH and m.amount_usd > service.policy.cap
    ]
    target = pending[0]

    with pytest.raises(PolicyViolation) as exc:
        service.confirm_match(target.id, _human(), rationale=None)
    assert "MISSING_RATIONALE" in str(exc.value)

    # With rationale, succeeds.
    confirmed = service.confirm_match(target.id, _human(), rationale="month-end review ok")
    assert confirmed.state == MatchState.CONFIRMED


def test_above_threshold_engine_returns_approval_envelope(service: ReconciliationService):
    """Engine attempting confirm above $10k returns RequireHumanApproval, not raise."""
    result = service.run_recon_pass(_engine_actor())
    requires_approval = result.requires_approval
    # At least one proposed match should be over threshold (the seed has many).
    assert any(
        clause.reason.value == "MATERIALITY_OVER_THRESHOLD" for _, clause in requires_approval
    )


def test_llm_proposal_lands_in_proposed_with_envelope(service: ReconciliationService):
    """LLM proposing a match: enters PROPOSED_MATCH source='llm', requires human."""
    # Ensure starting state is fresh and predictable.
    service.run_recon_pass(_engine_actor())
    # Find an unmatched GL — ones that the engine couldn't match.
    unmatched_gl = [e for e in service.list_entries(side="GL", state="UNMATCHED")]
    if not unmatched_gl:
        pytest.skip("No UNMATCHED GLs after recon pass — dataset coverage too high")
    # Find any UNMATCHED SL we can pair against; this is a deliberate LLM proposal,
    # not an engine match.
    unmatched_sl = service.list_entries(side="SL", state="UNMATCHED")
    if not unmatched_sl:
        pytest.skip("No UNMATCHED SLs to propose against")

    from closegate_engine.domain.models import MatchType

    result = service.propose_match(
        gl_entry_id=unmatched_gl[0].entry_id,
        sl_entry_ids=[unmatched_sl[0].entry_id],
        match_type=MatchType.FUZZY,  # LLM-flagged near-miss
        actor=_llm(),
        rationale="similar amount and counterparty",
    )
    assert result.match.source.value == "llm"
    assert result.match.state == MatchState.PROPOSED_MATCH
    assert result.requires_human_approval is True

    # Same LLM session cannot self-confirm.
    with pytest.raises(PolicyViolation) as exc:
        service.confirm_match(result.match.id, _llm(), rationale="checking")
    assert "SOD_SAME_ACTOR" in str(exc.value)


def test_reject_engine_match_without_rationale_blocks(service: ReconciliationService):
    result = service.run_recon_pass(_engine_actor())
    target = result.matches_proposed[0]
    with pytest.raises(PolicyViolation) as exc:
        service.reject_match(target.id, _human(), rationale="")
    assert "MISSING_RATIONALE" in str(exc.value)


def test_reject_engine_match_with_rationale_returns_entries_to_unmatched(
    service: ReconciliationService,
):
    result = service.run_recon_pass(_engine_actor())
    pending = [m for m in result.matches_proposed if m.state == MatchState.PROPOSED_MATCH]
    target = pending[0]
    out = service.reject_match(target.id, _human(), rationale="wrong counterparty")
    assert out.match.state == MatchState.REJECTED
    # GL + SL entries returned to UNMATCHED.
    for eid in [target.gl_entry_id, *target.sl_entry_ids]:
        e = next(x for x in service.list_entries() if x.entry_id == eid)
        assert e.state == EntryState.UNMATCHED


def _pending_with(service: ReconciliationService, *, on_1030: bool, above_cap: bool | None):
    from closegate_engine.store import db as dbmod

    result = service.run_recon_pass(_engine_actor())
    cx = dbmod.connect(service.settings.db_path)
    try:
        for m in result.matches_proposed:
            if m.state != MatchState.PROPOSED_MATCH:
                continue
            touches_1030 = "1030" in service._account_codes_for_match(cx, m)
            over = m.amount_usd > service.policy.threshold(m)
            if touches_1030 == on_1030 and above_cap in (None, over):
                return m
    finally:
        cx.close()
    raise AssertionError("seed has no pending match of the requested shape")


@pytest.mark.parametrize(
    ("on_1030", "above_cap", "reason"),
    [(True, None, "ACCOUNT_FORCED_HUMAN"), (False, True, "MATERIALITY_OVER_THRESHOLD")],
)
def test_llm_reject_routed_to_human_and_match_stays_proposed(
    service: ReconciliationService, on_1030: bool, above_cap: bool | None, reason: str
):
    """#85: an llm: actor with a rationale cannot discount a match on an
    always-human account or above materiality; a human decides."""
    target = _pending_with(service, on_1030=on_1030, above_cap=above_cap)
    out = service.reject_match(target.id, _llm(), rationale="looks like a duplicate")
    assert out.requires_human_approval is True
    assert out.clause is not None and out.clause.reason.value == reason
    assert out.match.state == MatchState.PROPOSED_MATCH
    events = service.get_audit_trail(match_id=target.id, limit=20)
    assert events[0].event_type == "APPROVAL_REQUIRED"
    assert events[0].payload_json["reason"] == reason
    assert not any(e.event_type == "MATCH_REJECTED" for e in events)
    for eid in [target.gl_entry_id, *target.sl_entry_ids]:
        e = next(x for x in service.list_entries() if x.entry_id == eid)
        assert e.state == EntryState.PROPOSED_MATCH

    # A human can still reject it.
    done = service.reject_match(target.id, _human(), rationale="confirmed duplicate")
    assert done.match.state == MatchState.REJECTED
