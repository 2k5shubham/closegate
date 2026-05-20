# Loom walkthrough script (5–7 min)

The brief asks for a 5–10 minute screen recording explaining the system to
a mixed audience. This is the script we'll record against. Total target
~6 min.

## Intent of the walkthrough

The rubric scores Communication & Walkthrough 20%. The thing being scored
is "the ability to explain a technical system to a mixed audience" —
finance stakeholders + technical reviewers. The script favours decisions
and trade-offs over implementation details. The viewer should leave with:

- A clear mental model of the four boxes (Vue / Agent / Engine+MCP / Eval).
- Confidence that the SoD story is real, not documented.
- Headline eval numbers and what they do and don't mean.
- Two or three concrete things this would change about any US finance team's close cycle.

## Script

### 0:00 — Frame the problem (40s)

> "Most US finance teams close monthly across multiple entities and rails.
> The bottleneck isn't the easy 60% of GL/SL pairs that match exactly —
> it's the long tail: the $0.18 fee differences, the batch settlements, and
> the genuine exceptions. That tail is where SOX exposure lives. Today it's
> an analyst in Excel with five browser tabs. closegate replaces that with
> three things: a deterministic matching engine wrapped in MCP, a
> natural-language interaction service with human-in-the-loop controls, and
> an evaluation harness."

Show the assignment brief PDF for one second, then jump to the codebase.

### 0:40 — Architecture in one breath (60s)

Pull up `docs/01-architecture.md` and show the topology diagram.

> "Four boxes. Vue talks to a FastAPI agent service. The agent service
> talks to a separate engine + MCP server process. Two SQLite databases.
> The MCP boundary is real — the agent has no Python import path into
> the engine; everything goes through MCP HTTP. That's the trust boundary
> for SOX traceability."

Pause on the diagram. Point to:

- "Engine owns `recon.db`. Append-only audit log with database triggers."
- "Agent owns `agent.db`. Sessions, chat, telemetry, pending approvals."
- "X-Actor-Id on every MCP call says who is asking. The LLM cannot
  impersonate the human because tools never accept actor as a parameter."

### 1:40 — Demo: Workspace tab (90s)

`make demo`, browser opens to the Workspace tab.

> "KPIs at the top. 5 confirmed, 61 awaiting review, 17 unmatched. $4M of
> GL exposure on this close. 61 of those proposals are above the
> materiality threshold — those need a human."

Click an above-threshold proposed match.

> "Here's a $23k match. Side-by-side GL and SL view. The amounts and
> reference fields agree exactly. Approve."

Modal opens. Required-rationale field above threshold.

> "Modal asks for rationale because we're above $10k. The footer says
> 'captured to the audit trail per pe-brief.md, override-logging rule'.
> That's the literal source of the rule, traceable to the brief."

Type "month-end review verified", click Approve.

> "Confirmed. The KPI strip updated. One more thing happened that you
> can't see — the agent service called the engine MCP using my human
> actor identity, not the LLM's. The proposer was `engine:v1`; the
> confirmer is `human:demo-user`. Different actor IDs. Segregation of
> duties passes."

### 3:10 — Demo: chat + approval round-trip (60s)

Switch to the chat panel.

> "Now ask the LLM to do work. 'Propose matches for unreconciled entries.'"

Send. Agent responds; an inline approval card appears.

> "Agent saw a fuzzy match it would propose, but it can't confirm — even
> if I told it to. Two reasons. First, the policy gate runs server-side
> and doesn't read prompts. Second, the agent's identity is the LLM
> session, and the engine refuses confirms where proposer equals
> confirmer. The card surfaces the verbatim rule from the spec."

Click "Review & approve". Modal opens. Rationale, approve.

> "Approved. The agent loop resumes. Same pattern: agent proposes via
> the LLM identity; human confirms via the human identity; engine sees
> two distinct actors and lets it through."

### 4:10 — Demo: Advanced tab + audit (50s)

Switch to Advanced → Audit trail.

> "Every state change writes a row. POLICY_VIOLATION, APPROVAL_REQUIRED,
> MATCH_PROPOSED, MATCH_CONFIRMED. Filter by match ID; expand a row."

Click a `POLICY_VIOLATION` row to expand.

> "The payload carries the verbatim rule text from the spec — not an enum,
> the literal sentence. Plus a JSON-pointer source. An auditor inspecting
> this log sees exactly which clause was enforced for every blocked event.
> That's the SOX traceability story."

Switch to MCP inspector.

> "Quick aside — this is the debug surface. I can call any tool with any
> actor ID. Try confirming a match as its proposer."

Pick `confirm_match`, paste a match ID, set actor to `engine:v1` (the
proposer of an engine match).

> "Denied. SoD same actor. Verbatim rule text in the response. The gate
> isn't reading prompts; it's checking IDs."

### 5:00 — Eval headline (50s)

Switch to Eval Results.

> "Four dimensions. Matching accuracy: macro-F1 1.000 across all 83 GLs.
> Override-policy enforcement: 21 of 21 scenarios pass with verbatim
> rule text on every blocked event. Adversarial: 25 hand-authored attacks
> across 6 categories — none reach the gate. Latency: engine p95 under
> 14ms; the bottleneck is the LLM round-trip, not the matcher."

Briefly show the confusion matrix and the per-category pass rates.

> "Important distinction: this is synthetic data. A perfect score on the
> assignment seed tells me the engine implements the spec, not that it
> generalizes to messy production GL/SL streams. The docs/06-evaluation
> page lists what real-data benchmarks a production version would need —
> PaySim for scale, SEC EDGAR for taxonomies, a held-out close cycle from
> the deploying entity."

### 5:50 — Trade-offs & what next (40s)

> "Three trade-offs to call out. We didn't build authentication —
> single demo human, single LLM session per chat. We didn't build
> exception aging on a timer — the structural pieces are there, but
> a take-home doesn't have a cron. We chose a strict operator stance —
> the LLM cites verbatim spec text on refusals and never softens the
> message. All documented in docs/07."

> "What I'd build next: real-data benchmarks at 50× and 500× the seed,
> a graded summary-quality eval, and the exception-aging cron. The
> architecture is set up for those — they're additive, not refactors."

### 6:30 — Close (15s)

> "Repo is at github... README has the quickstart. docs/ has the deeper
> dives. Thanks."

## Recording notes

- Resolution: 1920×1200 or 2560×1440. Make code legible.
- Mic: clean cardioid; no mouse-click amplification.
- One take if possible. Two takes max — the second is for the "I should
  have said X" passes.
- Don't read the script literally. Hit the structural points; let the
  language be natural.
- Pace: 130-150 wpm. The script is ~900 words → 6 min target.
- If running long, drop the MCP inspector demo (~30s) before the
  audit demo. The audit demo is the SoD story made visible — keep it.
