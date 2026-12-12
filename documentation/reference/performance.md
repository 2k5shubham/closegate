---
title: closegate performance benchmarks — matcher, gate, audit log
description: Reproducible benchmarks for closegate's three hot paths — the matcher, the policy gate, and the audit log — with p50/p95 numbers and how to run them.
---

# Performance reference (v1.0)

<div class="answer-box" markdown>
**closegate publishes reproducible benchmarks for its three hot paths**: the matcher (~2,400 matches/sec p50), the policy gate (~2,000,000 decisions/sec p50), and the audit log (~115,000 rows/sec p50), captured on a 2024 M3 MacBook Pro against the SaaS seed pack. Run them yourself via `make bench` or `uv run python -m bench.run_all`. Each benchmark reports `min / p50 / p95 / max` plus the derived `p50 ops/sec` rate.
</div>

These are the three hot paths every closegate adopter exercises: **the matcher**, **the policy gate**, and **the audit log**.

## Headline numbers

Captured on a 2024 MacBook Pro M3 (10-core, 24 GB RAM), Python
3.12, SQLite WAL mode, against the SaaS seed pack (~150 entries):

| Benchmark | p50 throughput |
|---|---|
| Matcher (full recon pass) | **~2,400 matches/sec** |
| Policy gate (per evaluate call) | **~2,000,000 decisions/sec** |
| Audit log write (in one transaction) | **~115,000 rows/sec** |

For comparison: the eval harness's per-period numbers (different
methodology — runs through the full MCP transport) report engine
p95 of **13.7 ms** with the same hardware class.

## What this means in practice

For a typical mid-market finance team:

- **A single recon pass over 5,000 entries** completes in well
  under one second.
- **The gate is never the bottleneck.** A 2M decisions/sec gate
  serves the per-tool-call traffic of every adopter we've spoken
  to with three orders of magnitude headroom.
- **Audit log writes scale to the close-week peak.** Even a
  60-day-batched close with 100k state transitions writes in
  under a second.

Adopters running on smaller hardware (a containerized 2-vCPU
deployment) should expect linear scaling — roughly half the
throughput, still comfortably above what a finance close
demands.

## Methodology

Each benchmark is a standalone script in `bench/`:

| File | What it measures |
|---|---|
| `bench/run_all.py::bench_matcher_throughput` | One full recon pass against a freshly-seeded DB. Reports the count of matches proposed. |
| `bench/run_all.py::bench_gate_decision_latency` | 1,000 calls to `closegate_policy.gate.evaluate` with happy-path confirm context. Pure function; no I/O. |
| `bench/run_all.py::bench_audit_log_write_rate` | 5,000 audit rows written via the canonical `dbmod.tx(cx)` + `AuditRepo.write` path, in one transaction. |

The harness uses `time.perf_counter()` and `statistics` from the
stdlib — no `pytest-benchmark` dep, so the numbers are reproducible
in any closegate-engine venv without extra installs.

## How to interpret the JSON report

Output schema (`schema: closegate-bench-v1`):

```json
{
  "schema": "closegate-bench-v1",
  "runs_per_benchmark": 5,
  "benchmarks": {
    "matcher_throughput": {
      "runs": 5,
      "min_s": 0.024,
      "p50_s": 0.027,
      "p95_s": 0.029,
      "max_s": 0.272,
      "last_result": 66,
      "p50_ops_per_sec": 2400.5
    },
    ...
  }
}
```

- `min_s` / `p50_s` / `p95_s` / `max_s`: wall-clock seconds per
  benchmark iteration
- `last_result`: the count of items processed in the final
  iteration (matches proposed, gate decisions, audit rows)
- `p50_ops_per_sec`: derived rate at the median latency

The `max_s` on the matcher benchmark is typically much higher
than `p50_s` on the first iteration only — Python import +
SQLite WAL warmup costs land on run 1. The reported `p50` /
`p95` numbers reflect steady-state.

## What to do if your numbers regress

The benchmarks are reproducible — if your numbers diverge
significantly from the headline figures above, the likely causes:

1. **Hardware**: scaling is approximately linear with CPU; the
   headline numbers are M-series.
2. **Storage**: SQLite WAL on SSD ≫ NVMe ≫ HDD ≫ network volume.
   Run `sqlite3 data/recon.db "PRAGMA journal_mode;"` to confirm
   WAL mode.
3. **Python interpreter**: CPython 3.12 reference; 3.11 and
   earlier ~10% slower; PyPy not tested.
4. **Background load**: the matcher uses a single Python process;
   noisy CPU neighbours skew results.

For a regression in your CI, capture the baseline numbers in a
known-good environment and re-run on every release tag. The
v1.0 launch checklist (`about/v1-launch-checklist.md`) includes
a benchmark-step.

## What's not measured

- **MCP transport latency** — the eval harness covers this via
  `engine:run_recon_pass` p95 ~14 ms (transport included).
- **End-to-end agent latency** — bound by the LLM provider's
  round-trip; not closegate's surface.
- **Postgres backend** — the `PostgresBackend` scaffold doesn't
  ship working SQL yet; once adopters wire it, this page should
  add a parallel column.
- **Concurrency under load** — closegate is single-writer per
  SQLite database by design; concurrent reads scale via WAL. The
  v1.x roadmap may add a multi-DB benchmark; not v1.0 scope.

## See also

- [`bench/run_all.py`](https://github.com/esploro-group/closegate/blob/main/bench/run_all.py)
  — the source of truth for the benchmarks
- [Eval harness results](../about/roadmap.md) — the broader
  quality + latency dashboard
- [v1.0 launch checklist](../about/v1-launch-checklist.md) — where
  these numbers feed the go/no-go decision
