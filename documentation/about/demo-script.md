---
title: closegate 3-minute demo script — Loom + conference walkthrough
description: Word-for-word script for a 3-minute closegate demo video — reconciliation, AP three-way match, payment-run SoD, and the policy-gate refusal moment.
---

# 3-minute demo script

<div class="answer-box" markdown>
**A word-for-word script for a 3-minute closegate demo video.** Built
for Loom or any screen-recording tool, the script walks the workspace,
the awaiting-review queue, the verbatim policy-clause refusal, AP
three-way match, and the payment-run SoD chain — all in under three
minutes. Use it as the maintainer-facing template; any community member
can record their own version against their own deployment.
</div>

Word-for-word script for a 3-minute Loom (or any screen-recording
tool) introducing closegate. Cut twice already to stay under 3
minutes; cut again if you find redundancy. Aim for a single take.

The script is **maintainer-facing** — it lives in the docs so any
community member can record their own version against their own
deployment. The same script doubles as the talking points for a
conference demo or a sales-engineering walkthrough.

## What you need before you record

- A fresh `closegate` install with the SaaS seed loaded:
  ```sh
  closegate-engine seed
  closegate-engine recon
  ```
- The web workspace running locally (`make demo`).
- One above-materiality match staged in the proposed-review queue.
- One escalated match in the escalation inbox so you can demo the
  resolve flow.
- 1080p screen recording at 30fps; close all unrelated tabs and
  Slack notifications.

## The script

> **(00:00 — 00:10)** *Hello, I'm <name>, and this is closegate.
> closegate is the policy chokepoint for finance AI agents. If your
> team is putting Claude or Cursor anywhere near the general ledger,
> closegate is the gate that keeps the audit team happy.*
>
> *(showing the workspace home page)*

> **(00:10 — 00:30)** *Here's the workspace. The KPI strip shows
> the close in motion — confirmed matches in green, awaiting review
> in amber, exceptions in rose, plus a sparkline trend over the
> last six closes. Up top, an amber banner: this deployment has
> three entities — US parent, UK sub, DE sub — closing across
> three time zones. The matcher knows about the gap, and surfaces
> the overlap window where a posting could land in different
> periods for different entities.*
>
> *(point at the multi-tz overlap banner; expand it briefly)*

> **(00:30 — 01:00)** *The middle panel is the awaiting-review
> queue. Each card is a proposed match the engine produced. The
> ones marked "above materiality" can't be auto-approved by
> policy — they require a human plus a rationale. Let's open one.*
>
> *(click the first above-materiality match)*
>
> *Side-by-side diff. GL entry on the left, SL entry on the right.
> Amount variance is highlighted. The agent's reasoning is below.
> The Approve button is disabled until I type a rationale — I'll
> type "verified vs source PDF." Now I can confirm.*

> **(01:00 — 01:20)** *Critically — if I tried to approve a match
> that I myself had proposed, the gate would refuse with the
> verbatim policy clause from `policy.yaml`. Same actor can't be
> both proposer and confirmer. Segregation of duties enforced
> structurally, not by team discipline. That's the headline control.*
>
> *(demonstrate self-approval rejection if pre-staged; otherwise
> verbally describe it)*

> **(01:20 — 01:50)** *On the right column: anomaly panel and
> escalation inbox. Anomaly panel surfaces patterns the matcher
> can't see — duplicate references, sensitive-account postings,
> fat-finger amounts near the materiality threshold. Each carries
> a verbatim explanation. Click any signal to see the evidence.*
>
> *(expand one anomaly signal)*
>
> *The escalation inbox handles manager review requests. Same SoD
> chain: only the named approver can resolve; only the originator
> can withdraw. All wired to Slack + Teams via outbox-pattern
> delivery so chat outages don't block the gate.*

> **(01:50 — 02:20)** *Switch tabs to AP three-way match. Same
> framework, different workflow. The matcher checks each invoice
> against its purchase order and goods receipt. Seven possible
> outcomes — OK, price variance, quantity variance, missing PO,
> missing GR, vendor mismatch, and the security-sensitive one:
> vendor bank change. Bank-change runs first; even a clean PO and
> GR can't override a mismatched IBAN.*
>
> *(open an invoice with VENDOR_BANK_CHANGE outcome; show the
> rose banner)*

> **(02:20 — 02:45)** *And the canonical demo — payment-run
> submission. Requestor proposes; approver approves; payer
> submits. Three distinct human identities, each enforced by the
> gate. A compromised single account structurally cannot push a
> payment through.*
>
> *(briefly show the audit trail of one payment run with three
> distinct actor_ids)*

> **(02:45 — 03:00)** *Everything you saw is open source under
> Apache-2.0. Pip-installable. MCP-native — works with Claude
> Desktop, Cursor, OpenAI Apps SDK, Mastra. Try the demo via
> `uvx closegate-engine init`. Docs at docs.esploro.group/closegate/. Thanks
> for watching.*

## Editing notes

- Add a quick title card with the closegate logo + tagline at
  00:00. Hold for 1 second; under-do.
- Optional: cursor-zoom on every click. Loom has this built-in.
- Background music: skip it. The audience is finance + security.
  Silence reads as serious; music reads as marketing.
- End-card: GitHub URL + docs URL + `npm i -g @smithery/cli &&
  smithery install closegate-engine` for the impatient.

## Where to publish

- **Loom**: best for the README hero embed. Loom's player loads
  fast and supports speed controls (auditors watch at 1.5x).
- **YouTube (unlisted)**: backup hosting + better long-term URL
  stability. Embed the YouTube version on the docs site.
- **MCP registry listing** can carry a video URL field — paste
  the YouTube link there.

## Companion artifacts

- [Video tutorial library](../tutorials/video-library.md) — the
  five tutorial scripts (each ~5 min, deeper than this overview)
- [Auditor walkthrough script](../for-auditors/walkthrough-script.md)
  — the 60-min live walkthrough; takes the same flow but at audit
  depth
- [Launch announcement](launch-announcement.md) — what to post
  alongside the video drop
