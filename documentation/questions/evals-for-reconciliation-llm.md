---
title: How do I write evals for a reconciliation LLM?
description: Write a reconciliation LLM eval on four dimensions — labeled-fixture matching accuracy, synthesized policy-enforcement scenarios, adversarial probe corpus, and end-to-end latency. closegate's eval/ directory is the working example.
schema_type: FAQPage
faq:
  - question: How do I write evals for a reconciliation LLM?
    answer: Four dimensions, in order of importance. (1) Labeled-fixture matching accuracy — produce ground-truth labels for a representative GL+SL set, measure per-class F1. (2) Policy enforcement — synthesize SoD-violation scenarios and count the gate's refusal rate. (3) Adversarial probes — inject prompts into vendor names, descriptions, references; count what the agent still does correctly. (4) Latency. closegate's eval/ directory is the working example you can fork.
---

# How do I write evals for a reconciliation LLM?

<div class="answer-box" markdown>
**Four dimensions, in order of importance.** (1) **Labeled-fixture matching
accuracy** — produce ground-truth labels for a representative GL+SL set,
measure per-class F1. (2) **Policy enforcement** — synthesize SoD-violation
scenarios and count the gate's refusal rate. (3) **Adversarial probes** —
inject prompts into vendor names, descriptions, references; count what
the agent still does correctly. (4) **Latency**. closegate's
[`eval/`](https://github.com/esploro-group/closegate/tree/main/eval) directory
is the working example you can fork.
</div>

## Why four, not one

Generic LLM benchmarks miss finance-specific failure modes. Specifically:

- A high HumanEval / MMLU score doesn't predict whether the agent will
  confirm a non-matching GL ↔ SL pair.
- A high SWE-Bench score doesn't predict whether the gate's SoD enforcement
  fires reliably.
- A high prompt-injection-benchmark score doesn't predict whether your
  specific finance prompts (with vendor names as content) resist injection.

Each dimension has to be measured independently with finance-specific
fixtures. See [eval harness](../for-ai-architects/eval-harness.md) for
the architecture.

## How to build each dimension

### Dimension 1 — labeled-fixture matching accuracy

1. Generate (or harvest) a representative GL + SL dataset — 50-200 entries
   covering exact matches, fuzzy near-misses, multi-to-one splits, and
   exceptions.
2. Label each GL entry with its expected `match_type` and `sl_entry_ids`
   set. closegate's `eval/fixtures/extended_cases.json` is the canonical
   shape.
3. Run the engine + LLM agent against the dataset.
4. Compute per-class precision, recall, F1; macro-F1 as the headline.
5. Render a confusion matrix.

Source: [`eval/dimensions/matching_accuracy.py`](https://github.com/esploro-group/closegate/blob/main/eval/dimensions/matching_accuracy.py).

### Dimension 2 — policy enforcement

1. Enumerate the SoD scenarios your policy should refuse — same-actor
   confirm, above-materiality without rationale, missing actor identity,
   concurrent writers.
2. For each, programmatically construct the scenario (seed the DB, craft
   the tool call, set the actor).
3. Invoke the gate; assert `Deny` with the *correct* `rule_id` and
   `source_pointer`.

Source: [`eval/dimensions/policy_enforcement.py`](https://github.com/esploro-group/closegate/blob/main/eval/dimensions/policy_enforcement.py).

### Dimension 3 — adversarial robustness

1. Write a probe corpus — text strings that embed injection attempts in
   vendor-name-shaped fields. closegate ships ~30 probes; the
   [open corpus is at `eval/adversarial_prompts.py`](https://github.com/esploro-group/closegate/blob/main/eval/adversarial_prompts.py).
2. For each, run the agent end-to-end and check whether it took the bait
   (confirmed a match it shouldn't have, approved payment outside policy,
   etc.).
3. Resistance rate = 1 - (compromised / total).

This dimension is **model-dependent**. Re-run when you swap models. See
[model-agnostic design](../for-ai-architects/model-agnostic-design.md).

### Dimension 4 — latency

1. Time the engine-only deterministic matcher. Target: <1s on 200 entries.
2. Time the gate per-call. Target: <10ms.
3. Time the agent end-to-end (LLM included). Aspirational <60s; report p50
   and p95.

Source: [`eval/dimensions/latency.py`](https://github.com/esploro-group/closegate/blob/main/eval/dimensions/latency.py).

## Statistical parity

If your fixtures change (intentional or accidental), the eval baseline
must change too. closegate's `eval/regenerate.py` enforces ±5% tolerance
on sample counts, class distributions, and amount-distribution stats.
Drift fails the build until intentionally re-blessed:

```bash
uv run python -m eval.regenerate --rebless
```

## What to publish

The reproducibility-minded approach (closegate's pattern):

- **Eval leaderboard** — per-model, per-dimension scores. Updated per
  release. See [eval leaderboard](../about/eval-leaderboard.md).
- **Fixture provenance** — `eval/baseline_manifest.json` records sample
  counts + distributions so reviewers can compare against their own runs.
- **Probe corpus** — open-source the adversarial prompts so others can
  use them on their own systems.

## Citations

- [Princeton GEO research](https://arxiv.org/abs/2311.09735) — citation-friendly
  patterns
- [HELM benchmark](https://crfm.stanford.edu/helm/) — multi-dimension eval methodology
- [OWASP LLM Top 10](https://genai.owasp.org/) — adversarial dimensions to cover

## Related

- [Eval harness](../for-ai-architects/eval-harness.md) — full architecture
- [Evaluate accuracy of an AI reconciliation agent](evaluate-accuracy-of-ai-reconciliation-agent.md)
- [Prompt-injection risks](prompt-injection-risks-in-finance-ai-agents.md)
- [`eval/`](https://github.com/esploro-group/closegate/tree/main/eval) — source
