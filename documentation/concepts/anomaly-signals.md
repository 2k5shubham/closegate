---
title: Anomaly signals in closegate reconciliation
description: How closegate surfaces duplicate references, sensitive-account postings, and near-threshold fat-finger amounts as first-class anomaly signals during reconciliation.
---

# Anomaly signals

<div class="answer-box" markdown>
**Anomaly signals are first-class operator alerts** that closegate raises alongside the matcher and exception queue. The reconciliation workflow flags entries fitting well-known patterns — duplicate references, sensitive-account postings, fat-finger amounts near threshold — and surfaces them on the workspace's **Anomaly signals** panel. Each signal carries a **verbatim explanation** the operator quotes back when investigating, with the same discipline as a policy-gate `rule_text`.
</div>

Anomaly detection runs **alongside** the matcher and the exception
queue. The matcher classifies entries; the anomaly detector adds
context the matcher alone can't see (cross-entry correlations like
duplicate references, account-sensitivity context, near-threshold
amounts).

## Signals shipped today (alpha)

| Signal | Severity | What it catches |
|---|---|---|
| `DUPLICATE_REFERENCE` | HIGH if every linked entry is unresolved; MEDIUM otherwise | Same `reference` posted to the same `account_code` more than once within the lookback window (default 30 days). The most common AP-fraud signal — vendor double-billing. |
| `SENSITIVE_ACCOUNT_POSTING` | HIGH | Any unresolved entry on an account flagged in `policy.yaml` as forced-HITL (e.g. customer-funds segregation, intercompany). Already routes through the gate; surfacing it on the anomaly panel keeps it visible at the operator's top-of-queue. |
| `ROUND_FAT_FINGER` | MEDIUM | Amount within 1 % of the materiality threshold from below (e.g. $9,995 against a $10,000 threshold). Catches both genuine fat-finger errors and deliberate threshold-evasion attempts. |

## What the operator sees

The workspace shows a panel above the exceptions queue:

> **Anomaly signals**   3 active  ·  **2 HIGH**  ·  1 MED
>
> [HIGH] Sensitive account · 1 entry · account 1030 — *Why* / *✕*
> [HIGH] Duplicate reference · 2 entries · account 2010 — *Why* / *✕*
> [MED ] Fat-finger near threshold · 1 entry · account 1110 — *Why* / *✕*

Clicking *Why* opens the verbatim explanation plus the evidence dict
(JSON the agent or a human reviewer can quote in a ticket). The *✕*
button dismisses the signal **for this session only** — a dismissal is
not persisted (and explicitly not audit-logged) because dismissals are
about workspace tidiness, not gate decisions. To suppress a signal
permanently, change the input (resolve the underlying entry, tune
`materiality_threshold_usd`, etc.) — the signal will stop firing on
the next refresh.

## How it works

Three layers:

1. **Pure detector** (`closegate_policy.anomalies`) — stateless
   `detect_duplicate_references`, `detect_sensitive_account_postings`,
   `detect_round_fat_finger`. Each takes a list of
   `EntrySnapshot` + a `DetectorContext` (materiality threshold,
   sensitive-accounts set, lookback window) and returns a list of
   `AnomalySignal`. Pure, deterministic, 21 tests pinned.
2. **Surface** — `recon://anomalies` MCP resource (runs all registered
   detectors against the current entries) → `/anomalies` agent REST
   proxy → `AnomalyPanel.vue` in the workspace.
3. **Extension** — adopters write their own detector and register it:

   ```python
   from closegate_policy.anomalies import (
       AnomalySignal, AnomalySeverity,
       DetectorContext, EntrySnapshot, register_detector,
   )

   def detect_weekend_postings(
       entries: list[EntrySnapshot],
       ctx: DetectorContext,
   ) -> list[AnomalySignal]:
       out = []
       for e in entries:
           if e.ts.weekday() >= 5:
               out.append(AnomalySignal(
                   signal="WEEKEND_POSTING",
                   severity=AnomalySeverity.MEDIUM,
                   explanation=(
                       f"Entry {e.entry_id} posted on a weekend "
                       f"({e.ts.strftime('%A')}). Verify with the originator."
                   ),
                   linked_entry_ids=[e.entry_id],
               ))
       return out

   register_detector(detect_weekend_postings)
   ```

   No engine code changes needed — the registered detector runs on
   the next `recon://anomalies` read.

## Why a separate panel from the exceptions queue

The **exceptions queue** is a workflow state: entries the matcher
couldn't reconcile, ranked by magnitude and age. The **anomaly
panel** is an analytical view: cross-entry patterns that the matcher's
per-entry view can't see. Both are useful at different times:

- *During close week:* operators work the exceptions queue (must-clear).
- *During audit prep:* operators scan the anomaly panel (must-document).

A duplicate-reference signal often spans entries that *individually*
look fine to the matcher — only the cross-entry view reveals the
duplication. Likewise, a sensitive-account posting may already be
PROPOSED_MATCH but still warrants signalling because of who owns the
account.

## Caveats

- The default lookback window is 30 days; adopters tune via
  `DetectorContext.duplicate_lookback`. Longer windows catch slower
  duplicate-billing schemes but cost more memory.
- `ROUND_FAT_FINGER` uses a 1% absolute window. Adopters with very
  high materiality thresholds (>$100,000) may want a narrower
  percentage to keep noise down.
- Dismissals are **session-local**. If you want to permanently
  suppress a class of signal, fix the input (resolve the entry, tune
  the threshold) or unregister the detector. We deliberately do not
  let UI dismissals tune the gate.

## See also

- [Exceptions and recovery](exceptions-and-recovery.md) — the
  workflow-state queue
- [HITL approvals](hitl-approvals.md) — the approval inbox
- [Multi-timezone close overlap](multi-tz-close-overlap.md) — a
  related close-week signal surfaced as its own banner (M2.4)
