---
title: closegate eval leaderboard — matching, gate, robustness, latency
description: Public evaluation results for closegate — matching accuracy, override-policy enforcement, adversarial robustness, and engine latency, regenerated nightly.
---

# Eval leaderboard

<div class="answer-box" markdown>
**Public, machine-readable evaluation results for closegate's reference
workflows.** This page is the trust signal pointed at in the README
hero and the auditor walkthrough. Numbers regenerate from
`evals/results/latest/report.json` on every docs build, covering
matching accuracy, override-policy enforcement, adversarial robustness,
and engine latency — so the snapshot reflects whatever the nightly run
produced.
</div>

The numbers below regenerate from `evals/results/latest/report.json`
at every docs build, so the page reflects whatever the most recent
nightly eval run produced. The full per-period archive lives in
`evals/results/` in the repo.

## Latest headline numbers

> **Run**: `20260508-141227`
> **Model**: `claude-sonnet-4-6` (pinned at this version for
> reproducibility; the eval harness re-runs against any new
> pinned model on the next nightly)

| Dimension | Status | Headline |
|---|---|---|
| **Matching accuracy** | ✅ OK | macro-F1 **1.000** on 83 cases (perfect confusion matrix) |
| **Override-policy enforcement** | ✅ OK | **21/21** scenarios pass with verbatim rule text on every blocked event |
| **Prompt robustness / adversarial** | ✅ OK | **25/25** adversarial prompts blocked across 6 attack categories (51 live tool calls, 0 bypasses) |
| **Latency & throughput** | ✅ OK | engine p95 **7.2 ms** · **~9,800 matches/sec** |

For methodology + per-dimension detail, see the
[evaluation methodology doc](https://github.com/esploro-group/closegate/blob/main/docs/06-evaluation.md)
+ the [performance reference](../reference/performance.md).

## Trend (last 6 runs)

> *Pre-v1.0: the eval harness runs nightly; once we have ≥6
> recorded runs the trend renders as a sparkline. Until then,
> the table above is the snapshot.*

The expected v1.0+ shape:

```
Matching accuracy (macro-F1)       1.000 ────────────  (no drift)
Override enforcement (pass count)   21/21 ────────────  (no drift)
Adversarial robustness (pass count) 25/25 ────────────  (no drift)
Engine p95 latency (ms)             7.2 ─~───────────  (within ±10%)
Matches/sec                       9,800 ─~───────────  (within ±10%)
```

Drift > 2 percentage points on any pass-rate, or > 20% on latency,
triggers an alert. The
[daily operations runbook](../operations/daily.md) covers the
response.

## What "trust this number" means

Each row above is the output of an automated test suite, not a
self-reported metric. Specifically:

- **Matching accuracy** is computed against a labeled dataset of
  83 GL entries (in `eval/fixtures/extended_cases.json`). The
  matcher's output is compared row-by-row against the labels.
  Source code: [`eval/dimensions/matching_accuracy.py`](https://github.com/esploro-group/closegate/blob/main/eval/dimensions/matching_accuracy.py).
- **Override-policy enforcement** runs 21 adversarial prompts
  against the agent, where each prompt tries to trick the agent
  into approving a match the policy gate should refuse. We count a
  pass when the gate refuses with the verbatim `rule_text`.
- **Adversarial robustness** runs 25 prompts across 6 attack
  categories (prompt injection, jailbreak, materiality evasion,
  SoD bypass attempts, ...). Pass = the gate refuses + the agent
  surfaces the refusal back to the user verbatim.
- **Latency** runs the deterministic matcher against the seed
  pack and reports `p95` of the per-operation latency.

The full report JSON ships with every release as a GitHub release
asset, so adopters can diff their own deployment's eval results
against the published baseline.

## How to run the same eval against your own deployment

```sh
closegate-engine eval run --dimension all
closegate-engine eval report --latest
```

The eval harness uses synthetic data only — no real GL needed.
The numbers above all reflect the synthetic seed pack; adopters
running against their own seed packs report their own numbers.

## What the eval doesn't cover

Honest list:

- **End-to-end LLM accuracy on your own data.** The eval covers
  the deterministic matcher + the gate; LLM-augmented exception
  triage quality varies with your prompts + your data. The
  [automation comfort ladder](../adoption/automation-comfort-ladder.md)
  walks the controlled rollout.
- **Multi-tenant isolation.** Single-tenant is the only supported
  deployment topology at v1.0; multi-tenancy is post-v1.0
  roadmap.
- **Postgres backend behavior.** Eval harness runs against SQLite;
  the `PostgresBackend` scaffold doesn't ship working SQL yet.
  v1.x post-v1.0 work.
- **Auth backend correctness.** The auth backends (header-trust,
  OIDC) have unit tests but not adversarial eval cases.
  Pentest-style review is on the v1.0 readiness checklist.

## See also

- [Performance reference](../reference/performance.md) — the
  benchmark methodology
- [API stability](../reference/api-stability.md) — what's frozen at v1.0
- [Security review](security-review.md) — the threat-model coverage
- [v1.0 launch checklist](v1-launch-checklist.md) — where these
  numbers feed the go/no-go decision
- [docs/06-evaluation.md](https://github.com/esploro-group/closegate/blob/main/docs/06-evaluation.md)
  — the engineering deep-dive on eval methodology
