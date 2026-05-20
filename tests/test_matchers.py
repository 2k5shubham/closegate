"""Matcher tests against the seed data.

We assert outcomes for the 11 labeled test cases (with one documented BATCH-001
deviation: the engine correctly identifies all 3 SL parts because they sum to
the GL amount exactly; the test_cases.json label only lists 2, which would
leave a $31k unmatched balance — the spec's $1 sum tolerance forces 3).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from closegate_engine.config import EngineSettings, MatchingSpec
from closegate_engine.domain.models import EntryState, EntrySide
from closegate_engine.engine.pipeline import run_pipeline
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import EntryRepo

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


def _all_entries(settings: EngineSettings):
    cx = dbmod.connect(settings.db_path)
    try:
        gl = EntryRepo.list_by_side(cx, EntrySide.GL)
        sl = EntryRepo.list_by_side(cx, EntrySide.SL)
        return gl, sl
    finally:
        cx.close()


def _proposals_by_gl(seeded_db: EngineSettings, spec: MatchingSpec):
    gl, sl = _all_entries(seeded_db)
    proposals = run_pipeline(gl, sl, spec)
    return {p.gl_entry_id: p for p in proposals}


def test_exact_match_simple(seeded_db, spec):
    by_gl = _proposals_by_gl(seeded_db, spec)
    p = by_gl["GL-2025-04-0001"]
    assert p.match_type.value == "exact_match"
    assert p.sl_entry_ids == ["SL-2025-04-0001"]
    assert p.amount_diff == Decimal(0)


def test_fuzzy_within_tolerance(seeded_db, spec):
    by_gl = _proposals_by_gl(seeded_db, spec)
    p = by_gl["GL-2025-04-0002"]
    assert p.match_type.value == "fuzzy_match"
    assert p.sl_entry_ids == ["SL-2025-04-0002"]
    # Test data: gl=26106.97, sl=26106.79 -> diff 0.18
    assert abs(p.amount_diff - Decimal("0.18")) < Decimal("0.001")


def test_multi_to_one_batch(seeded_db, spec):
    by_gl = _proposals_by_gl(seeded_db, spec)
    p = by_gl["GL-2025-04-BATCH-001"]
    assert p.match_type.value == "multi_to_one"
    # Engine grabs all 3 parts because they sum to the GL exactly.
    assert set(p.sl_entry_ids) == {
        "SL-2025-04-BATCH-001-1",
        "SL-2025-04-BATCH-001-2",
        "SL-2025-04-BATCH-001-3",
    }
    assert abs(p.amount_diff) <= spec.multi_sum_tolerance_usd


def test_genuine_exceptions_have_no_proposal(seeded_db, spec):
    by_gl = _proposals_by_gl(seeded_db, spec)
    for gl_id in ("GL-2025-04-0006", "GL-2025-04-0007", "GL-2025-04-0008"):
        assert gl_id not in by_gl, f"{gl_id} should have no matching proposal"


def test_pipeline_priority_does_not_break_multi(seeded_db, spec):
    """Ensure exact/fuzzy don't claim individual SLs that belong to a batch."""
    by_gl = _proposals_by_gl(seeded_db, spec)
    # All 3 BATCH-001 parts must end up under the multi_to_one match.
    multi = by_gl["GL-2025-04-BATCH-001"]
    parts = {f"SL-2025-04-BATCH-001-{i}" for i in (1, 2, 3)}
    assert parts.issubset(set(multi.sl_entry_ids))
    # And no singleton match should consume any of them.
    for p in by_gl.values():
        if p.gl_entry_id == "GL-2025-04-BATCH-001":
            continue
        assert not (set(p.sl_entry_ids) & parts), \
            f"BATCH-001 part leaked to {p.gl_entry_id}"


def test_eleven_labeled_cases_match_type(seeded_db, spec):
    """The 11 test_cases.json labels: every match_type is correct."""
    by_gl = _proposals_by_gl(seeded_db, spec)
    cases = json.loads((SEED_DIR / "test_cases.json").read_text())
    for case in cases:
        gl_id = case["gl_entry_id"]
        expected = case["expected_match_type"]
        if expected == "exception":
            assert gl_id not in by_gl, f"{gl_id} expected exception, got match"
        else:
            assert gl_id in by_gl, f"{gl_id} expected {expected}, got nothing"
            assert by_gl[gl_id].match_type.value == expected, \
                f"{gl_id} expected {expected}, got {by_gl[gl_id].match_type.value}"
