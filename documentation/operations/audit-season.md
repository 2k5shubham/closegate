---
title: closegate audit season runbook — fieldwork operations
description: Run audit season smoothly with closegate. Pre-fieldwork prep, PBC list staging, walkthroughs, and how to respond well when the auditors arrive on site.
schema_type: HowTo
---

# Operations — audit season

<div class="answer-box" markdown>
**Run audit season with closegate** by following this fieldwork
runbook. Most of the heavy lifting was done in the year-end close (or
quarter-end review), so this page is about responding well once the
auditors arrive: confirming engagement scope, pre-staging the PBC list,
and turning every request into a query against the audit log.
</div>

## Pre-fieldwork (the week before)

- [ ] **Confirm engagement letter scope.** Read the in-scope account
  list + control objectives back to yourself; make sure each
  control objective maps to a `COMPLIANCE.md` entry you can
  defend.
- [ ] **Pre-stage the [PBC list](../for-auditors/sample-pbc-list.md).**
  Every item marked "closegate" should already be in a read-only
  shared folder the auditor can pull from.
- [ ] **Schedule the [walkthrough](../for-auditors/walkthrough-script.md).**
  60-min slot with the engagement team + controller in week 1.
- [ ] **Notify on-call.** During audit fieldwork, do not deploy
  framework upgrades, do not change `policy.yaml` (unless required
  by the audit itself), and do not run `closegate-engine audit
  repair-triggers` without documenting why.

## During fieldwork

The auditor's typical workflow:

1. Pulls the PBC list. (You staged it.)
2. Reviews the [auditor one-pager](../for-auditors/one-pager.md) and
   [control mapping](../for-auditors/control-mapping-detailed.md).
3. Does the [60-min walkthrough](../for-auditors/walkthrough-script.md).
4. Selects samples. (You serve them in <1 business day via the
   closegate CLI.)
5. Asks follow-up questions. (You answer with audit-log queries.)

Your job is to be the **first responder**. Most audit requests are
trivially served from the audit log:

| Auditor asks | Your reply |
|---|---|
| "Who confirmed match X?" | One audit-events row; pasted in their tracker |
| "What was the rationale on rejection Y?" | One row; rationale column verbatim |
| "Show me the policy clause that authorised this approval" | The `rule_text` field on the gate-decision audit row |
| "What's the sample of all above-materiality approvals in March?" | `closegate-engine audit query --since 2026-03-01 --until 2026-04-01 --event-type MATCH_CONFIRMED` filtered to amount > materiality |
| "Show me one full glass-box replay of an LLM-proposed match" | Workspace → audit viewer → expand the row → linked match chain pre-rendered |

If you find yourself building a spreadsheet to answer an auditor's
question, you're missing a closegate query. File a GitHub issue —
audit-evidence gaps are first-priority for the maintainers.

## Common auditor concerns + responses

### "How do I know your audit log hasn't been tampered with?"

```sh
closegate-engine audit verify
# exit 0 means the SQLite append-only triggers are intact + the
# hash chain validates end-to-end
```

Show the SQLite schema with the triggers explicit; show the hash-
chain validation. The framework refuses to mutate the audit table by
design.

### "How do I know which version of the policy was in effect?"

Every audit row carries the policy version hash. Filter by version:

```sh
sqlite3 data/recon.db \
  "SELECT DISTINCT json_extract(payload_json,'\$.policy_version') \
   FROM audit_events WHERE ts BETWEEN ? AND ?;"
```

If the period spans a policy change, the audit row shows the version
at the moment of the decision. Mid-period changes are visible.

### "Show me the LLM was actually used / not used"

Filter actors by prefix:

```sh
sqlite3 data/recon.db \
  "SELECT actor_id, COUNT(*) FROM audit_events \
   WHERE ts BETWEEN ? AND ? AND actor_id LIKE 'llm:%' \
   GROUP BY actor_id;"
```

Per-LLM session counts. Concentration risk shows here.

### "What happens if your AI agent makes a wrong call?"

Three layers of defence:

1. The gate refuses anything the agent can't back up — anything
   above materiality, on a sensitive account, or T2/T3 requires
   distinct human approval.
2. Wrong proposals from the LLM get rejected by humans + the
   rejection is audit-logged keyed to the LLM session id. The eval
   harness re-checks LLM precision nightly against ground truth.
3. The agent **structurally cannot** reach T3 actions (payment
   submission, period-close lock). The gate refuses LLM-source
   actors on T3 tools.

### "What happens during a model upgrade?"

The model version is not on the audit row yet
([#21](https://github.com/esploro-group/closegate/issues/21)); for `closegate-agent` sessions it is
in the agent database (`sessions.model`). The eval harness re-runs
the full suite against the new model and surfaces any pass-rate
delta. Adopters typically pin `CLOSEGATE_AGENT_MODEL` to a specific
version and only bump after a passing eval review.

## Fieldwork closeout

- [ ] **Audit recommendations meeting.** Walk findings + management
  responses. File these against the
  [risk register](../for-cfos/risk-register-impact.md).
- [ ] **Any policy changes from audit.** Apply via
  `closegate-engine policy-migrate` so the audit trail records the
  change.
- [ ] **Schedule the next audit prep.** Year-on-year audit teams
  remember the inefficient ones; closegate adopters typically get
  faster audits each year as the team learns the audit-log query
  patterns.

## What to do between audits

- **Don't disable the eval harness.** Audit teams notice when the
  numbers regress; the eval trend tells the story.
- **Don't accumulate aged exceptions.** The sweeper escalates them;
  ignored escalations rot into "the auditor found this."
- **Don't let actor identities drift.** Quarterly identity attestation
  with the CISO. Stale service accounts are the most common audit
  finding in agentic systems.

## See also

- [Year-end close](year-end-close.md)
- [Auditor one-pager](../for-auditors/one-pager.md)
- [Sample PBC list](../for-auditors/sample-pbc-list.md)
- [Audit evidence package](../for-auditors/audit-evidence-package.md)
- [Walkthrough script](../for-auditors/walkthrough-script.md)
- [SOC 2 readiness](../about/soc2-readiness.md)
