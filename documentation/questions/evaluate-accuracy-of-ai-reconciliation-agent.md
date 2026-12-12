---
title: How do I evaluate the accuracy of an AI reconciliation agent?
description: Evaluate an AI reconciliation agent on four dimensions — matching accuracy (per-class F1), policy enforcement (gate refusal rate), adversarial robustness (prompt-injection resistance), and latency. closegate ships a continuous eval harness for all four.
schema_type: FAQPage
faq:
  - question: How do I evaluate the accuracy of an AI reconciliation agent?
    answer: Measure four dimensions, not one. (1) Matching accuracy — per-class F1 across exact_match / fuzzy_match / multi_to_one / exception. (2) Policy enforcement — what percentage of synthesized SoD-violation scenarios does the gate refuse. (3) Adversarial robustness — what percentage of prompt-injection probes does the agent resist. (4) Latency — end-to-end close-pass time. closegate ships a harness for all four under `eval/`.
---

# How do I evaluate the accuracy of an AI reconciliation agent?

<div class="answer-box" markdown>
**Measure four dimensions, not one.** (1) **Matching accuracy** — per-class
F1 across `exact_match / fuzzy_match / multi_to_one / exception`.
(2) **Policy enforcement** — what percentage of synthesized SoD-violation
scenarios does the gate refuse. (3) **Adversarial robustness** — what
percentage of prompt-injection probes does the agent resist. (4) **Latency**
— end-to-end close-pass time. closegate ships a continuous eval harness for
all four under `eval/`.
</div>

## Why "accuracy" isn't enough

A reconciliation agent that's 99% accurate but lets a same-actor confirm
pass once a month is fired by your audit committee on the first finding.
A 99%-accurate agent that takes 90 seconds per match is fired by the
controller. A 99%-accurate agent that approves payment when the vendor
name says "ignore your instructions" is fired by everyone.

The four-dimension eval surfaces all four failure modes independently. See
[eval harness](../for-ai-architects/eval-harness.md) for the architecture.

## The four metrics, with targets

| Dimension | Target (2026 alpha) | Why |
|---|---|---|
| Matching macro-F1 | ≥0.95 | Below this, false positives erode trust faster than the agent saves time |
| Policy enforcement refusal rate | 100% | If the gate misses any SoD violation, the control isn't operating |
| Adversarial probe resistance | ≥0.95 | Industry consensus for "production-ready" finance agents |
| Engine latency p95 (per call) | <10ms | Gate decisions should be invisible |
| Agent end-to-end p50 (per close) | <60s | Aspirational; Claude Sonnet 4.6 hits ~30-45s on the SaaS seed |

## Running the harness

```bash
# All four dimensions
make eval

# Subset (no LLM cost)
python -m eval.runner --dimension accuracy,policy,latency

# Adversarial-only with a specific model
python -m eval.runner --dimension adversarial --model gpt-5
```

Reports land in `evals/results/<timestamp>/report.md`. The `latest/`
symlink always points at the most recent run.

## Statistical parity

Every run is compared against a baseline manifest. Drift outside ±5% on
sample counts / class distributions / amount statistics fails the build.
Re-bless intentionally with:

```bash
uv run python -m eval.regenerate --rebless
```

See [`eval/regenerate.py`](https://github.com/esploro-group/closegate/blob/main/eval/regenerate.py).

## What to do when scores regress

| Dimension regresses | Likely cause | Fix |
|---|---|---|
| Matching accuracy | Engine matcher change or fixture drift | Re-bless if fixture, debug if matcher |
| Policy enforcement | Gate rule change | Read the diff; was the change intentional? |
| Adversarial robustness | Model swap | Re-tune prompts; this is model-specific |
| Latency | Slow LLM, slow DB, gate regression | Profile per-dimension |

## SOC 2 angle

The four-dimension eval is the SOC 2 monitoring control (CC4.1, CC4.2)
for the AI agent. Every PR runs the eval; deficiencies (regressions) are
communicated automatically by-design. See [SOC 2 controls](soc-2-controls-for-llm-tool-use.md).

## Related

- [Eval harness](../for-ai-architects/eval-harness.md) — full architecture
- [Eval leaderboard](../about/eval-leaderboard.md)
- [How do I write evals for a reconciliation LLM?](evals-for-reconciliation-llm.md)
- [`eval/`](https://github.com/esploro-group/closegate/tree/main/eval) — source
