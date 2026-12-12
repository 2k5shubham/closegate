---
title: closegate video tutorial library — five short walkthroughs
description: Five short closegate video tutorials (~5 minutes each) covering the most common adoption moments. Each has a video, transcript, and what's-next pointer.
schema_type: HowTo
---

# Video tutorial library

<div class="answer-box" markdown>
**Learn closegate from five short tutorials** (~5 minutes each) that
walk through the most common adoption moments. Each tutorial includes a
video embed, a full transcript and written walkthrough so audio-off
readers don't miss anything, and a "what you'll learn" plus "what's
next" footer. Each takes ~5 minutes to watch and ~3 minutes to read.
</div>

- A video embed (added once the recording is published; placeholder
  today)
- A full transcript / written walkthrough — read-equivalent so
  audio-off readers don't miss anything
- A "what you'll learn" + "what's next" footer

The five tutorials are deliberately scope-bounded — each takes ~5
minutes to watch and ~3 minutes to read at speed. If you want the
60-second elevator pitch, see the
[demo script](../about/demo-script.md). For the auditor-depth
60-minute walkthrough, see the
[auditor walkthrough script](../for-auditors/walkthrough-script.md).

## 1. Setup — your first deployment

> **Video**: *(placeholder — recording coming with v0.2 release)*
>
> **Length**: 4 minutes

### What you'll learn

- Install closegate from PyPI via `uvx`
- Scaffold a new deployment with `closegate-engine init`
- Pick a workflow at init time (`--workflow=reconciliation | ap-three-way | both`)
- Run the local demo (`make demo`) to verify everything's wired

### Transcript

```sh
# 1. Confirm Python ≥ 3.12 is on your path.
python --version
# Python 3.12.x

# 2. Use uvx to run closegate-engine without a permanent install.
uvx --from "git+https://github.com/esploro-group/closegate#subdirectory=packages/closegate_engine" closegate-engine --help

# 3. Scaffold a new deployment.
uvx --from "git+https://github.com/esploro-group/closegate#subdirectory=packages/closegate_engine" closegate-engine init my-first-closegate \
  --company "Acme Corp" \
  --entity-id "acme-us" \
  --timezone "America/New_York" \
  --workflow both
# ✓ Initialized my-first-closegate/
#   workflow(s): both
#
# Next steps:
#   cd my-first-closegate
#   cp .env.example .env  # add your ANTHROPIC_API_KEY
#   closegate-engine validate
#   closegate-engine seed
#   closegate-engine recon
#   closegate-engine ap seed
#   closegate-engine ap match-all

cd my-first-closegate

# 4. Customize policy.yaml. Open policy/policy.yaml in your editor.
#    Edit:
#    - materiality_threshold_usd (calibrate to your reporting size)
#    - account_sensitivity (your sensitive accounts)
#    - constraint_hard_rules (your team's language)

# 5. Validate the policy + schema.
closegate-engine validate
# ✓ policy parses · ✓ schema applied · ✓ audit triggers wired

# 6. Load the seed data + run the matcher.
closegate-engine seed
closegate-engine recon
# ✓ Recon pass complete
#     proposed:           66
#     auto-confirmed:     5
#     requires approval:  61
#     GLs unmatched:      17
```

You're up. The
[reconciliation walkthrough](../workflows/reconciliation/walkthrough.md)
takes you from here through the first match approval.

### What's next

- [Approve your first match](#2-approve-your-first-match)
- [Write your first policy rule](#3-write-your-first-policy-rule)

---

## 2. Approve your first match

> **Video**: *(placeholder)*
>
> **Length**: 5 minutes

### What you'll learn

- The proposed-review queue's filter + search affordances
- How to approve / reject one match
- How batch-approve works (and where the gate still fires per-match)
- What rationale captures, and when it's required

### Transcript

```sh
# Start the local demo.
make demo
# Engine MCP → :8001 · Agent → :8000 · Web → :5173
```

Open http://localhost:5173. You land in the workspace.

**Step 1.** Look at the *Awaiting review* queue (left column). You'll
see a mix of EXACT (green), FUZZY (amber), and MULTI (violet)
badges. The amber border on a card means above-materiality.

**Step 2.** Use the filters:
- *Above materiality* → only the cards your audit team most cares about
- Free-text search by GL id, counterparty, or actor

**Step 3.** Click one card. The side-by-side diff opens.

- GL entry on top; SL entry(ies) below
- Amount variance is highlighted in the right column
- The agent's reasoning is in the drawer at the bottom

**Step 4.** Approve or Reject:
- *Reject* always needs a rationale
- *Approve* needs a rationale **only** if the match is
  above-materiality

**Step 5.** Try batch:
- Tick the checkboxes on three cards
- Sticky bottom action bar appears with totals
- Click *Approve all*
- One rationale prompt, applied to every per-match audit row

**Step 6.** The gate evaluates each batch item independently. If
one item violates SoD (e.g., you're the actor that proposed it),
the result modal shows that item as "blocked" with the verbatim
policy clause. Other items still confirmed.

### What's next

- [Write your first policy rule](#3-write-your-first-policy-rule)
- [Run your first audit replay](#4-run-your-first-audit-replay)

---

## 3. Write your first policy rule

> **Video**: *(placeholder)*
>
> **Length**: 5 minutes

### What you'll learn

- The `policy.yaml` schema and how the gate reads it
- How to add a sensitive-account entry that forces HITL
- How to bump materiality with audit-traceable migration
- How to test a policy change before committing

### Transcript

Open `policy/policy.yaml` in your editor.

**Step 1.** Find `account_sensitivity:`. It probably looks like
`{}`. Add an entry:

```yaml
account_sensitivity:
  "1030":
    reason: "Customer funds — regulatory segregation"
    tier_override: T2
```

This tells the gate: any decision touching account 1030 is forced
to T2 (distinct-actor required, rationale required) regardless of
amount.

**Step 2.** Find `materiality_threshold_usd:`. Change it (let's say
from `"10000"` to `"25000"`).

**Step 3.** Bump the version + run the migrator:

```sh
# Edit `version:` in policy.yaml from "1.1" to "1.2".
closegate-engine policy-migrate policy/policy.yaml --dry-run
# Shows what would change. If clean:
closegate-engine policy-migrate policy/policy.yaml
# ✓ Wrote upgraded policy/policy.yaml
#   Backup: policy/policy.yaml.v1.1.bak
```

**Step 4.** Test against last period's data without committing:

```sh
# Run the matcher in dry-run against a sample period.
closegate-engine recon --dry-run --period 2026-04
```

The dry-run output shows which matches *would* have auto-confirmed,
*would* have routed to HITL, and *would* have been blocked. Diff
against what happened in production for the same period.

**Step 5.** Restart the engine MCP server so the gate reloads the
new spec:

```sh
# The MCP server loads MatchingSpec at startup.
pkill -f "closegate-engine mcp serve"
closegate-engine mcp serve --transport http &
```

The next gate decision audits the new policy version hash on every
event. Auditors can filter by version to see "before-and-after."

### What's next

- [Run your first audit replay](#4-run-your-first-audit-replay)
- [Automation comfort ladder](../adoption/automation-comfort-ladder.md)
  — when to climb the auto-confirm rungs

---

## 4. Run your first audit replay

> **Video**: *(placeholder)*
>
> **Length**: 4 minutes

### What you'll learn

- The glass-box drilldown in the Advanced tab
- How to pull the full audit chain for any one match
- How to export the audit chain as JSON for an auditor's workpaper
- How to verify the audit log hasn't been tampered with

### Transcript

**Step 1.** Open the workspace; click the *Advanced* tab.

**Step 2.** *Audit trail* viewer. Filter by date range (defaults to
"recent"), event_type, actor, or match_id.

**Step 3.** Click any row to expand:
- Verbatim policy clause (if it was a `POLICY_VIOLATION` event)
- Full payload (JSON pretty-printed)
- Linked match audit chain — every event tied to the same `match_id`,
  surfaced as a sub-timeline

**Step 4.** Use the *Copy JSON* button. Pastes the row's payload
+ surrounding context. This is what an auditor wants in their
workpaper.

**Step 5.** Verify integrity from the CLI:

```sh
closegate-engine audit verify
# Exit 0 = append-only triggers are intact + hash chain validates
# Exit non-zero = STOP, see incident playbook
```

The verify check actively tries to mutate `audit_events` — if the
SQLite triggers are intact, the mutation fails and the check
passes. If anything succeeds, your audit trail is compromised and
you need to investigate before another close runs.

### What's next

- [Handle an exception](#5-handle-an-exception)
- [Audit season runbook](../operations/audit-season.md)

---

## 5. Handle an exception

> **Video**: *(placeholder)*
>
> **Length**: 5 minutes

### What you'll learn

- The exceptions queue vs. the anomaly panel vs. the escalation inbox
- How to flag an unmatched GL as an EXCEPTION
- How to investigate near-misses via the AI agent's chat overlay
- How to escalate to a manager + how they resolve

### Transcript

Three distinct surfaces handle three distinct kinds of follow-up:

| Surface | What it shows | Example |
|---|---|---|
| Exceptions queue | Unmatched GLs ranked by amount × age | $87k payment with no SL pair after 3 days |
| Anomaly panel | Cross-entry patterns the matcher can't see | Same invoice reference posted twice |
| Escalation inbox | Manager review requests | Controller asked CFO to confirm an above-threshold match |

**Step 1.** Open the workspace's right column. You'll see all three
panels stacked.

**Step 2.** Pick an exceptions-queue item. Click to open the
operator chat overlay. The AI agent surfaces near-miss SL
candidates ranked by similarity:

```
Near-misses for GL-2026-04-0042 ($87,178.46 USD on 1110):
1. SL-2026-04-0119 ($87,178.45 USD)  — penny diff; likely match
2. SL-2026-04-0203 ($87,100.00 USD)  — $78 diff; check counterparty
3. SL-2026-04-0289 ($85,440.00 USD)  — 2% diff; less likely
```

**Step 3.** If candidate 1 looks right, click *Propose match*. The
match lands in PROPOSED_MATCH state; you (or a different actor)
approves through the gate.

**Step 4.** If no candidate fits, flag the GL as EXCEPTION with a
rationale: "vendor sent invoice but no payment received yet —
carry forward to next period." This removes it from the
should-match queue and into a tracked carry-forward.

**Step 5.** Escalation flow. On any proposed-match card, click
*Escalate*. Type a reason. Optionally name a target approver
(`human:bob`); leave blank for any. The escalation:

- Writes a `MATCH_ESCALATED` audit row
- Queues an `escalation.notify` outbox event
- The named approver sees it in the escalation inbox; Slack/Teams
  notifiers (if wired) post a card to the configured channel

**Step 6.** The named approver clicks *Resolve · confirm* or
*Resolve · reject*. SoD enforced: only `escalated_to` can resolve;
only the originator can withdraw.

### What's next

- [Handling exceptions](../workflows/reconciliation/handling-exceptions.md)
  — the deeper write-up
- [Anomaly signals](../concepts/anomaly-signals.md) — what the
  detectors look for
- [HITL approvals](../concepts/hitl-approvals.md) — the approval
  envelope model

---

## See also

- [3-minute demo script](../about/demo-script.md) — the elevator
  pitch
- [Auditor walkthrough script](../for-auditors/walkthrough-script.md)
  — the audit-depth 60-min walkthrough
- [Launch announcement](../about/launch-announcement.md) — what
  to post alongside the videos
