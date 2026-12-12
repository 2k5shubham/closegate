"""Eval runner — orchestrates the four dimensions and writes the report.

Usage:
    python -m eval.runner --dimension all
    python -m eval.runner --dimension accuracy,policy,latency
"""

from __future__ import annotations

import argparse
import os
from datetime import UTC, datetime
from pathlib import Path

from eval.dimensions import (
    adversarial_robustness,
    latency,
    matching_accuracy,
    policy_enforcement,
)
from eval.report import update_latest_symlink, write_report

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = REPO_ROOT / "seed"
FIXTURES = REPO_ROOT / "eval/fixtures/extended_cases.json"
RESULTS_ROOT = REPO_ROOT / "evals/results"


ALL_DIMENSIONS = ("accuracy", "policy", "adversarial", "latency")


def run(
    selected: list[str],
    *,
    model: str = "claude-sonnet-4-6",
    engine_mcp_url: str | None = None,
) -> Path:
    """Run the requested dimensions, write report, return run dir."""
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run_dir = RESULTS_ROOT / ts
    run_meta = {
        "timestamp": ts,
        "model": model,
        "seed_dir": str(SEED_DIR),
    }
    dimensions: list[dict] = []

    if "accuracy" in selected:
        dimensions.append(matching_accuracy.run(SEED_DIR, FIXTURES))
    if "policy" in selected:
        dimensions.append(policy_enforcement.run(SEED_DIR))
    if "adversarial" in selected:
        dimensions.append(
            adversarial_robustness.run(
                SEED_DIR,
                model=model,
                engine_mcp_url=engine_mcp_url,
            )
        )
    if "latency" in selected:
        dimensions.append(latency.run(SEED_DIR))

    md_path, json_path = write_report(run_dir, run_meta, dimensions)
    update_latest_symlink(RESULTS_ROOT, run_dir)
    print(f"\n✓ Report written: {md_path}")
    print(f"  JSON: {json_path}")
    print(f"  Run dir: {run_dir}")
    return run_dir


def parse_dimension_arg(arg: str) -> list[str]:
    if arg in ("all", ""):
        return list(ALL_DIMENSIONS)
    raw = [a.strip() for a in arg.split(",") if a.strip()]
    bad = [a for a in raw if a not in ALL_DIMENSIONS]
    if bad:
        raise SystemExit(f"unknown dimensions: {bad} (valid: {ALL_DIMENSIONS})")
    return raw


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the recon eval harness.")
    parser.add_argument("--dimension", default="all", help="comma-separated list, or 'all'")
    parser.add_argument("--model", default="claude-sonnet-4-6")
    parser.add_argument(
        "--engine-mcp-url",
        default=os.environ.get("CLOSEGATE_ENGINE_MCP_URL"),
        help="HTTP MCP URL; required for the adversarial dimension",
    )
    args = parser.parse_args()
    selected = parse_dimension_arg(args.dimension)
    run(selected, model=args.model, engine_mcp_url=args.engine_mcp_url)


if __name__ == "__main__":
    main()
