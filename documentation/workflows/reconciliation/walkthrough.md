---
title: Reconciliation walkthrough with closegate
description: A three-minute closegate walkthrough that takes you from a fresh deployment to a working GL-to-subledger reconciliation pass with proposed matches in HITL.
schema_type: HowTo
---

# Reconciliation — walkthrough

<div class="answer-box" markdown>
**This walkthrough takes ~3 minutes** to go from a fresh closegate deployment to a working GL-to-subledger reconciliation pass with proposed matches awaiting human review. You will seed 153 entries, inspect the starting `UNMATCHED` state, run the deterministic matchers, triage proposed matches through the policy gate, and confirm the audit log captured every actor and rationale. Every command is real and every output was captured from a live run.
</div>

A guided walkthrough from a fresh closegate deployment to a working
reconciliation pass with proposed matches awaiting human review. Every
command is real; every output below is captured from a live run.

Takes ~3 minutes once closegate is installed.

## Prerequisites

- closegate installed. Until the 0.1.1 PyPI release
  ([#3](https://github.com/esploro-group/closegate/issues/3)), install from GitHub as shown in
  the [README](https://github.com/esploro-group/closegate#quickstart) or run from a clone with
  `uv sync --all-packages`; `pip install closegate-engine` does not work yet.
- `CLOSEGATE_ACTOR_ID` exported — any string starting `human:`, `engine:`,
  or `llm:` (see [segregation of duties](../../concepts/segregation-of-duties.md))
- The repo's `seed/` directory available (or your own GL/SL data loaded
  through an [ingestion adapter](../../integrations/overview.md))

## 1. Seed the database

```sh
closegate-engine seed
```

```
✓ Seeded 83 GL + 70 SL (new). entries table now has 153 rows.
```

You now have 153 unreconciled entries — 83 on the General Ledger side, 70
on the Subledger side — sitting in state `UNMATCHED`.

## 2. Inspect the starting state

```sh
closegate-engine state
```

```
Entries
  UNMATCHED           153
Matches
  (no matches yet)
```

Nothing is matched yet — the matcher hasn't run.

## 3. Run the deterministic matcher

```sh
closegate-engine recon
```

```
✓ Recon pass complete
    proposed:           66
    auto-confirmed:     5
    requires approval:  61
    GLs unmatched:      17
```

The matcher fired the three strategies in order (exact → multi-to-one →
fuzzy) and produced:

- **5 auto-confirmed** — exact matches under your materiality threshold
  on non-sensitive accounts. These transition straight to `CONFIRMED`
  with an `engine:auto-confirm` audit row.
- **61 awaiting approval** — fuzzy or multi-to-one matches, or matches
  above materiality, or matches involving sensitive accounts. These sit
  in state `PROPOSED_MATCH` until a human acts on them via the gate.
- **17 GLs still unmatched** — no SL candidate within tolerance. These
  surface in the [exceptions queue](handling-exceptions.md).

Each row of the awaiting-approval table carries the **verbatim policy
reason** (`MATERIALITY_OVER_LIMIT`, `STRATEGY_REQUIRES_HUMAN`,
`ACCOUNT_FORCES_HUMAN`) and the `rule_source` pointer back to
`policy.yaml` — a controller can quote both in a ticket without opening
the file.

## 4. Inspect post-pass state

```sh
closegate-engine state
```

```
Entries
  CONFIRMED            10
  PROPOSED_MATCH      126
  UNMATCHED            17
Matches
  CONFIRMED             5
  PROPOSED_MATCH       61
```

The 5 auto-confirmed matches paired 10 entries (each match links a GL
to one-or-more SL); 61 proposed matches account for the rest.

## 5. Take action on a proposed match

Two ways:

1. **From the CLI** (low-volume / power-user)
   ```sh
   # List the awaiting queue
   closegate-engine matches PROPOSED_MATCH

   # Confirm one (above-materiality requires --rationale)
   closegate-engine confirm <match_id> --rationale "verified vs source PDF"

   # Or reject (rationale always required for engine-source matches)
   closegate-engine reject <match_id> --rationale "wrong counterparty"
   ```

2. **From the web workspace** (default; what your team actually uses)
   ```sh
   closegate-engine mcp serve --transport http &     # MCP backend on :8001
   closegate-agent serve --port 8000 &                # FastAPI on :8000
   (cd web && npm run dev)                            # Vue on :5173
   ```

   Open `http://localhost:5173`. The Workspace tab shows the proposed
   queue; click any card to see the side-by-side GL ↔ SL diff, then
   *Approve* or *Reject* with the required rationale.

   For batch work, the M2.1 multi-select + sticky action bar lets a
   controller approve dozens of clean matches in one click. The gate
   evaluates each one independently — SoD or materiality blocks
   surface per-match in the result.

Every gate decision writes an `audit_events` row carrying the actor,
event type (`MATCH_CONFIRMED` / `MATCH_REJECTED` / `POLICY_VIOLATION`),
verbatim rationale, and a snapshot of the policy clause that
authorised the transition.

## 6. Handle the unmatched + exceptions

```sh
closegate-engine state
# 17 UNMATCHED GLs — these need either:
#   - manual investigation (see handling-exceptions.md)
#   - escalation to a manager (M2.6 Escalate button)
#   - flagging as an EXCEPTION with a recorded rationale
```

The workspace's right column surfaces:

- The [anomaly panel](../../concepts/anomaly-signals.md) — duplicate
  references, sensitive-account postings, fat-finger amounts
- The [escalation inbox](../../concepts/hitl-approvals.md) — manager
  review requests routed via the gate
- The exceptions queue — ranked by amount × age

## 7. Verify the audit chain

```sh
closegate-engine audit verify
closegate-engine audit tail -n 10
```

The `verify` command actively tries to mutate the append-only audit
table — if it succeeds, you have a tamper-vulnerable database, and the
command exits non-zero. The `tail` shows the last N events with their
actor + event_type + match_id + rationale.

## 8. Generate the close summary

```sh
closegate-engine close-summary --account 1110
```

```json
{
  "scope": "account 1110",
  "kpis": {
    "CONFIRMED":      { "count": 38, "exposure_usd": "1245789.00" },
    "PROPOSED_MATCH": { "count":  6, "exposure_usd":  "187234.50" },
    "UNMATCHED":      { "count": 12, "exposure_usd":   "98432.00" },
    "EXCEPTION":      { "count":  3, "exposure_usd":   "23415.00" }
  },
  "match_count": 47,
  "narrative": "Close-ready summary (account 1110): 38 entries confirmed, 6 proposed pending review, 12 unmatched, 3 flagged as exceptions. 47 matches in flight."
}
```

This is the canonical artifact your controller hands to the audit team.

## What to do next

- [Handling exceptions](handling-exceptions.md) — the next-most-common
  follow-up after a recon pass
- [Month-end runbook](month-end-runbook.md) — the close-week sequencing
- [Troubleshooting](troubleshooting.md) — when the numbers don't add up
- [AP 3-way match walkthrough](../ap-3-way-match/walkthrough.md) — the
  second reference workflow
- [HITL approvals](../../concepts/hitl-approvals.md) — operator-side
  flow for the proposed queue
- [The approval envelope](../../concepts/the-approval-envelope.md) —
  what surfaces in inbox / Slack / Teams when HITL is required
