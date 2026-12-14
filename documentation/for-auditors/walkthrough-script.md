---
title: closegate auditor walkthrough script — 60-minute live demo
description: Reusable 60-minute script for the live audit walkthrough of a closegate-mediated close — framing, demo, controls, anomaly handling, and common auditor Q&A.
---

# Walkthrough script — 60 minutes with an auditor

<div class="answer-box" markdown>
**This is a reusable 60-minute script for the live audit walkthrough of a closegate-
mediated close.** The pilot lead and controller demo closegate to the engagement team;
the auditor steers based on their scope. It's **not** a deep-dive — that's the
[control mapping (detailed)](control-mapping-detailed.md) doc, read separately. The
walkthrough is the **live system in motion** — close demo, controls walkthrough,
anomaly handling, and the auditor's questions — so the auditor can see for themselves.
</div>

## Before the call

- [ ] Workspace logged in with **two distinct human actors** ready
  to switch between (so SoD is demo-able live).
- [ ] One proposed match staged above materiality (so the gate's
  HITL routing fires during demo).
- [ ] One past audit event with a `MATCH_ESCALATED` row so the
  glass-box drilldown has interesting content.
- [ ] Tab open to the
  [auditor one-pager](one-pager.md) and
  [`COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
  for reference.

## 0–10 min · framing

- Who's in the room, what's in scope for the audit, what the auditor
  most wants to see (the auditor talks; the pilot lead listens).
- One-paragraph framing of closegate as the **policy gate** sitting
  between AI agents and the ledger. **Not** a SaaS, **not** a vendor
  product — open-source framework on adopter's infra.
- Hand over the [one-pager](one-pager.md) PDF if not pre-shared.

## 10–25 min · live close demo

Drive the workspace screen-shared.

1. **Show the KPI strip.** Read out the headline numbers: confirmed,
   awaiting review, exceptions, GL exposure. Sparklines show last-6
   periods if data exists. (1 min)
2. **Show the multi-tz overlap banner** if a holdco is in scope.
   "Period boundary in UTC is here, our subs close at different
   instants, here's the gap window during which transactions land
   in different periods." (3 min)
3. **Open the awaiting-review queue.** Filter to *Above materiality*.
   Click a card.
4. **Walk the proposed match.** Side-by-side GL ↔ SL diff. The
   amount variance is highlighted. The rationale field is at the
   bottom; **rationale is required** for above-materiality. (3 min)
5. **Try to approve without rationale** → the form blocks. "This
   isn't a UI hint; the gate refuses the call." (1 min)
6. **Try to approve as the same actor that proposed it** → policy
   violation envelope returns with **verbatim rule text**. "The
   text the operator quotes is the text in `policy.yaml`. We don't
   summarize." (3 min)
7. **Switch to the second actor + approve correctly.** The audit
   row appears immediately. (1 min)
8. **Show the glass-box drilldown** on that audit row. The full
   payload + the linked match's audit chain are visible. Copy-JSON
   button for the workpaper. (3 min)

## 25–40 min · controls walkthrough

Reference [control mapping (detailed)](control-mapping-detailed.md)
on screen.

1. **SoD enforcement.** Show one `confirm_match` call rejected for
   self-approval. Walk the audit event that records the rejection.
   "This is your CC6.1 evidence — the system enforces it
   structurally, not by team discipline." (4 min)
2. **Materiality routing.** Show the policy clause for above-
   threshold confirms. Walk the matcher's routing decision against
   that clause for one sampled match. "Your SOX 404 narrative
   references this." (4 min)
3. **Audit trail integrity.** Run `closegate-engine audit verify`
   live. Show the SQLite triggers in the schema. "PCAOB AS 1215
   evidence. The triggers refuse `UPDATE` and `DELETE` on
   `audit_events`; if they ever get removed, this command exits
   non-zero and stops the close." (4 min)
4. **Identity attribution.** Show one event with an `llm:` actor id
   (the agent service uses `llm:<session id>`). "Every AI agent
   decision is logged under the agent's own identity, never a human's.
   The model name for the session is in the agent service's database;
   it is not on the audit row yet ([#21](https://github.com/esploro-group/closegate/issues/21))." (3 min)

## 40–50 min · anomaly + escalation

1. **Anomaly panel.** Click a HIGH-severity signal. Read the
   verbatim explanation. "These are cross-entry patterns the
   matcher can't see — duplicate references, sensitive-account
   postings, fat-finger near-threshold. Each carries the same
   verbatim-explanation discipline." (3 min)
2. **Escalation inbox.** If a pending escalation exists, walk it:
   originator, addressee, reason, the SoD-gated resolve buttons.
   "Same audit chain; same enforcement; chat notifier is optional
   surface, never the system of record." (4 min)
3. **Reasoning replay** on a closed match. Show the match's audit
   history (`recon://audit/match/{match_id}`): who proposed, the rule
   that sent it to a human, who confirmed and why. "For any event in
   the audit log you can see what made it fire." (3 min)

## 50–60 min · auditor's questions

Open floor. Common questions + answers:

- **"What about a compromised LLM token?"** The LLM cannot reach
  T2/T3 actions structurally — the gate refuses LLM auto-confirm.
  A compromised token can propose; cannot confirm. The audit row
  shows the proposed-then-rejected pair.
- **"How do you handle a stale eval baseline?"** The eval harness
  runs nightly; drift surfaces against the baseline within 24h. We
  alert if pass-rate drops > 2pp. The
  [eval results viewer](https://github.com/esploro-group/closegate/blob/main/web/src/components/advanced/EvalResultsViewer.vue)
  shows the rolling trend.
- **"What if you change the policy mid-period?"** Every gate
  decision is stamped with the policy version hash; the audit log
  carries it. A mid-period policy change shows up as two distinct
  versions across the period — you can audit each segment
  separately.
- **"Show me retention."** Backups go to immutable cold storage with
  7-year retention (per SEC 17 CFR 240.17a-4). The pilot lead
  pulls up the backup pipeline config — that's adopter-owned, not
  in closegate.
- **"What do I get when I ask 'who confirmed this match?'"** One
  audit row with actor + timestamp + rationale + policy clause.
  Live demo on any sampled match.

## After the call

- Send the auditor the [PBC list](sample-pbc-list.md) within 24
  hours.
- Schedule a follow-up if the auditor wants deeper coverage on any
  specific control. The
  [control mapping (detailed)](control-mapping-detailed.md) is the
  next-deeper page.

## Common audit-team responses

- *"This is more rigorous than what we usually see."* — common
  response in our pilots. The policy-gate + audit-log combination
  is unusual; most agentic vendors keep that layer closed-source.
- *"Walk me through one period."* — schedule a second 60-minute
  block. Use the [walkthrough.md](../workflows/reconciliation/walkthrough.md)
  CLI walkthrough as the script.
- *"What's your story when the framework gets updated?"* — see
  [`ROADMAP.md`](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md)
  versioning policy. `closegate-engine policy-migrate` handles
  `policy.yaml` schema bumps; the gate refuses to load
  un-migrated policies.

## See also

- [One-pager](one-pager.md)
- [Control mapping (detailed)](control-mapping-detailed.md)
- [Sample PBC list](sample-pbc-list.md)
- [Audit evidence package](audit-evidence-package.md)
