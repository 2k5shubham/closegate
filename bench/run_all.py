"""Run all closegate benchmarks and emit a JSON report.

Usage:
    uv run python -m bench.run_all
    # or via make:
    make bench

Each benchmark runs ``--runs`` (default 5) iterations and reports
min / p50 / p95 / max. Numbers go into
``documentation/reference/performance.md`` and the v1.0 launch
checklist.

Designed to run in <60 seconds on a 2024-vintage M-series Mac.
Adopters running on smaller hardware should expect linear scaling.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path

# ---------------------------------------------------------------------------
# Benchmark plumbing
# ---------------------------------------------------------------------------


def bench(fn, *, runs: int = 5) -> dict:
    """Run ``fn`` ``runs`` times; return min/p50/p95/max + the run count."""
    samples = []
    for _ in range(runs):
        t0 = time.perf_counter()
        result = fn()
        samples.append(time.perf_counter() - t0)
    return {
        "runs": runs,
        "min_s": min(samples),
        "p50_s": statistics.median(samples),
        "p95_s": sorted(samples)[max(0, int(runs * 0.95) - 1)],
        "max_s": max(samples),
        "last_result": result if isinstance(result, (int, float, str, dict)) else None,
    }


# ---------------------------------------------------------------------------
# Individual benchmarks
# ---------------------------------------------------------------------------


def bench_matcher_throughput(tmp: Path) -> int:
    """How many matches per second the deterministic matcher produces.

    Seeds a fresh DB with the SaaS seed (~150 entries) and runs one
    full recon pass. Returns the count of matches proposed.
    """
    from closegate_engine.config import EngineSettings, load_matching_spec
    from closegate_engine.domain.models import Actor, ActorKind
    from closegate_engine.engine.service import ReconciliationService
    from closegate_engine.store import db as dbmod
    from closegate_engine.store.seed import load_entries_into_db

    db_path = tmp / "bench-matcher.db"
    if db_path.exists():
        db_path.unlink()
    settings = EngineSettings(
        db_path=db_path,
        seed_dir=Path("seed"),
        demo_human_actor="human:bench",
        fixed_fx_eur_usd=Decimal("1.10"),
    )
    spec = load_matching_spec(settings.matching_spec_path)
    cx = dbmod.connect(settings.db_path)
    dbmod.apply_schema(cx)
    load_entries_into_db(cx, settings)
    cx.close()

    service = ReconciliationService(settings, spec)
    actor = Actor(id="engine:bench", kind=ActorKind.ENGINE, display_name="bench")
    result = service.run_recon_pass(actor)
    return len(result.matches_proposed)


def bench_gate_decision_latency(tmp: Path) -> int:
    """Per-call gate decision latency for the happy-path confirm.

    Uses ``closegate_policy.gate.evaluate`` directly so the number
    reflects the gate's own work, not transport overhead.
    """
    from closegate_engine.config import load_matching_spec
    from closegate_engine.engine.policy import Policy
    from closegate_policy.gate import (
        Action,
        ActorContext,
        MatchContext,
        evaluate,
    )

    # Reuse the engine's already-built PolicyConfig via the spec loader
    # — fewer moving parts than re-implementing the clause table here.
    spec = load_matching_spec(Path("seed/matching_spec.json"))
    policy = Policy(spec)
    config = policy._config  # internal: this is what evaluate() consumes

    match = MatchContext(
        match_id="bench-001",
        state="PROPOSED_MATCH",
        proposed_by="engine:v1",
        source="engine",
        match_type="exact_match",
        amount_usd=Decimal("9000.00"),
    )
    actor = ActorContext(id="human:alice", kind="human")

    N = 1000
    for _ in range(N):
        evaluate(
            action=Action.CONFIRM,
            match=match,
            actor=actor,
            match_account_codes=frozenset({"1110"}),
            rationale=None,
            config=config,
        )
    return N


def bench_audit_log_write_rate(tmp: Path) -> int:
    """How fast closegate writes audit rows via the canonical tx + insert path."""
    from closegate_engine.domain.models import AuditEvent
    from closegate_engine.store import db as dbmod
    from closegate_engine.store.repos import AuditRepo

    db_path = tmp / "bench-audit.db"
    if db_path.exists():
        db_path.unlink()
    cx = dbmod.connect(db_path)
    dbmod.apply_schema(cx)
    # First insert an actor so the FK on the audit row is satisfied.
    cx.execute(
        "INSERT INTO actors(id, kind, display_name) VALUES (?, ?, ?)",
        ("engine:bench", "engine", "bench"),
    )
    cx.commit()

    N = 5000
    with dbmod.tx(cx):
        for i in range(N):
            AuditRepo.write(
                cx,
                AuditEvent(
                    actor_id="engine:bench",
                    event_type="BENCH_NOOP",
                    rationale=f"bench row {i}",
                    payload_json={"i": i},
                ),
            )
    cx.close()
    return N


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--out",
        type=str,
        default="-",
        help="Output path for the JSON report (default: stdout).",
    )
    parser.add_argument(
        "--regenerate",
        action="store_true",
        help="Skip benchmarks; instead run the M0.8 eval fixture parity check.",
    )
    args = parser.parse_args(argv)

    if args.regenerate:
        from eval.regenerate import main as regenerate_main

        return regenerate_main([])

    with tempfile.TemporaryDirectory(prefix="closegate-bench-") as tmpdir:
        tmp = Path(tmpdir)
        report = {
            "schema": "closegate-bench-v1",
            "runs_per_benchmark": args.runs,
            "benchmarks": {
                "matcher_throughput": _annotate(
                    bench(lambda: bench_matcher_throughput(tmp), runs=args.runs),
                    derive_rate=True,
                ),
                "gate_decision_latency": _annotate(
                    bench(lambda: bench_gate_decision_latency(tmp), runs=args.runs),
                    derive_rate=True,
                ),
                "audit_log_write_rate": _annotate(
                    bench(lambda: bench_audit_log_write_rate(tmp), runs=args.runs),
                    derive_rate=True,
                ),
            },
        }

    rendered = json.dumps(report, indent=2)
    if args.out == "-":
        print(rendered)
    else:
        Path(args.out).write_text(rendered)
        print(f"wrote {args.out}")
    return 0


def _annotate(result: dict, *, derive_rate: bool = False) -> dict:
    """Add ops/sec for benchmarks where the last_result is a count."""
    n = result.get("last_result")
    p50 = result.get("p50_s")
    if derive_rate and isinstance(n, int) and p50 and p50 > 0:
        result["p50_ops_per_sec"] = round(n / p50, 1)
    return result


if __name__ == "__main__":
    sys.exit(main())
