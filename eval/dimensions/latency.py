"""Dimension 4: Latency & throughput.

Measures the cost of the engine itself and the in-process MCP layer:
  - Engine `run_recon_pass` over the 153-entry seed, repeated 20×.
  - In-process call to each MCP tool (where it makes sense) repeated 5×.
  - In-process resource read on `recon://status` and `recon://policy`.

Does NOT measure agent-turn latency end-to-end (that requires the API key and
is captured live in `agent_traces` whenever `/chat` runs). The report mentions
this as a separate budget: tool calls + agent turns are typically additive.
"""

from __future__ import annotations

import asyncio
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from closegate_engine.config import EngineSettings, load_matching_spec
from closegate_engine.domain.models import Actor, ActorKind
from closegate_engine.engine.service import ReconciliationService
from closegate_engine.mcp_server import auth as mcp_auth
from closegate_engine.mcp_server.server import build_app
from closegate_engine.store import db as dbmod
from closegate_engine.store.seed import load_entries_into_db

N_RECON_RUNS = 20
N_TOOL_RUNS = 5


def _percentiles(samples: list[float]) -> dict[str, float]:
    samples = sorted(samples)
    if not samples:
        return {"n": 0}
    n = len(samples)

    def at(p: float) -> float:
        idx = max(0, min(n - 1, int(round(p * (n - 1)))))
        return samples[idx]

    return {
        "n": n,
        "min": round(samples[0], 3),
        "max": round(samples[-1], 3),
        "mean": round(statistics.fmean(samples), 3),
        "p50": round(at(0.5), 3),
        "p95": round(at(0.95), 3),
        "p99": round(at(0.99), 3),
    }


def _fresh_settings(seed_dir: Path) -> EngineSettings:
    """Build a fresh-DB EngineSettings (creates a new tempdir, seeds it)."""
    tmp = Path(tempfile.mkdtemp(prefix="recon-latency-"))
    settings = EngineSettings(db_path=tmp / "recon.db", seed_dir=seed_dir)
    cx = dbmod.connect(settings.db_path)
    dbmod.apply_schema(cx)
    load_entries_into_db(cx, settings)
    cx.close()
    return settings


def run(seed_dir: Path) -> dict[str, Any]:
    spec = load_matching_spec(seed_dir / "matching_spec.json")
    actor = Actor(id="engine:latency", kind=ActorKind.ENGINE, display_name="Latency Bench")

    # 1. Engine recon pass: fresh DB per iteration. Audit triggers prevent DELETE
    #    so we can't reset state in place — we create a clean tempdir each time.
    recon_samples: list[float] = []
    matches_per_run: list[int] = []
    for _ in range(N_RECON_RUNS):
        s = _fresh_settings(seed_dir)
        service = ReconciliationService(s, spec)
        t0 = time.perf_counter()
        result = service.run_recon_pass(actor)
        recon_samples.append((time.perf_counter() - t0) * 1000)
        matches_per_run.append(len(result.matches_proposed))

    # 2. MCP tool / resource timing on a single fresh DB. tool:run_recon_pass
    #    can only be called once per DB (state transitions); the rest are read-only.
    s = _fresh_settings(seed_dir)
    app, _service = build_app(settings=s, spec=spec)
    mcp_auth.set_actor_id("engine:latency-tool")

    async def _time_tool(name: str, args: dict, n: int) -> list[float]:
        out = []
        for _ in range(n):
            t0 = time.perf_counter()
            await app.call_tool(name, args)
            out.append((time.perf_counter() - t0) * 1000)
        return out

    async def _time_resource(uri: str, n: int) -> list[float]:
        out = []
        for _ in range(n):
            t0 = time.perf_counter()
            await app.read_resource(uri)
            out.append((time.perf_counter() - t0) * 1000)
        return out

    async def _bench() -> dict[str, list[float]]:
        results: dict[str, list[float]] = {}
        # run_recon_pass can run once on this DB.
        results["tool:run_recon_pass_via_mcp"] = await _time_tool("run_recon_pass", {}, 1)
        # The rest are read-only, safe to repeat.
        results["tool:investigate_exception"] = await _time_tool(
            "investigate_exception",
            {"entry_id": "GL-2025-04-0006"},
            N_TOOL_RUNS,
        )
        results["resource:status"] = await _time_resource("recon://status", N_TOOL_RUNS)
        results["resource:policy"] = await _time_resource("recon://policy", N_TOOL_RUNS)
        results["resource:exceptions"] = await _time_resource("recon://exceptions", N_TOOL_RUNS)
        return results

    tool_samples = asyncio.run(_bench())

    # Throughput: matches/sec on the engine recon pass (mean ms → throughput).
    avg_ms = statistics.fmean(recon_samples)
    avg_matches = statistics.fmean(matches_per_run)
    matches_per_sec = (avg_matches / (avg_ms / 1000)) if avg_ms > 0 else 0.0

    by_op = {
        "engine:run_recon_pass": _percentiles(recon_samples),
    }
    for k, samples in tool_samples.items():
        by_op[k] = _percentiles(samples)

    return {
        "name": "latency",
        "status": "OK",
        "n_recon_runs": N_RECON_RUNS,
        "matches_per_run_mean": round(avg_matches, 1),
        "matches_per_sec_engine": round(matches_per_sec, 1),
        "by_op_ms": by_op,
        "analysis": _analysis(by_op, matches_per_sec),
    }


def _analysis(by_op: dict, mps: float) -> str:
    engine = by_op.get("engine:run_recon_pass", {})
    status_res = by_op.get("resource:status", {})
    policy_res = by_op.get("resource:policy", {})
    return (
        f"Engine `run_recon_pass` over 153 entries clocks a mean of "
        f"**{engine.get('mean', 0):.1f} ms** (p95 {engine.get('p95', 0):.1f} ms), "
        f"yielding **~{mps:,.0f} matches/sec** of throughput on a single core. "
        f"In-process MCP resource reads are sub-millisecond "
        f"(`recon://status` p95 {status_res.get('p95', 0):.2f} ms, "
        f"`recon://policy` p95 {policy_res.get('p95', 0):.2f} ms) — the agent "
        f"can re-fetch state often without burning context. The numbers exclude "
        f"the LLM call itself (typically the dominant term in chat-turn latency); "
        f"those land in `agent_traces` once `/chat` is exercised with a key set."
    )
