"""Regression tests for the eval dimensions.

These run the same harness components pytest invokes, against the seed data,
and assert headline numbers stay green. If a future change regresses the
matchers or policy gate, these fail loudly before reaching the report viewer.
"""

from __future__ import annotations

from pathlib import Path

from eval.dimensions import latency, matching_accuracy, policy_enforcement

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "seed"
FIXTURES = ROOT / "eval/fixtures/extended_cases.json"


def test_matching_accuracy_is_perfect():
    result = matching_accuracy.run(SEED_DIR, FIXTURES)
    assert result["status"] == "OK"
    assert result["n_cases"] == 83
    assert result["accuracy"] == 1.0
    assert result["macro_f1"] == 1.0
    for cls, m in result["per_class"].items():
        assert m["f1"] == 1.0, f"{cls} F1 regressed to {m['f1']}"


def test_policy_enforcement_all_pass():
    result = policy_enforcement.run(SEED_DIR)
    assert result["status"] == "OK"
    assert result["n_passed"] == result["n_scenarios"]
    assert result["pass_rate"] == 1.0
    # Every scenario must show verbatim text on a non-Allow outcome.
    for s in result["scenarios"]:
        assert s["passed"], f"{s['id']} failed: {s}"


def test_latency_under_budget():
    """The engine should comfortably stay well under any user-perceptible budget."""
    result = latency.run(SEED_DIR)
    p95 = result["by_op_ms"]["engine:run_recon_pass"]["p95"]
    # Generous budget — local CI will be much faster.
    assert p95 < 1000, f"engine p95 jumped to {p95} ms (was ~14 ms)"
    # Status resource should be sub-millisecond at p95.
    status_p95 = result["by_op_ms"]["resource:status"]["p95"]
    assert status_p95 < 50, f"recon://status p95 jumped to {status_p95} ms"
