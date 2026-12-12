---
title: What audit-trail requirements apply to AI-driven reconciliation?
description: AI-driven reconciliation must produce a tamper-evident, append-only audit trail with verbatim policy-rule citation, per-actor identity attribution, and deterministic replay. closegate's audit log meets all four.
schema_type: FAQPage
faq:
  - question: What audit-trail requirements apply to AI-driven reconciliation?
    answer: Four — (1) tamper-evident append-only storage (SOX 404, SOC 2 CC7.5), (2) per-actor identity attribution on every decision (CC6.1), (3) verbatim policy-rule citation for every gate decision (PCAOB walkthrough requirement), (4) deterministic replay so an external auditor can reconstruct the original decision. closegate's audit log meets all four via SQLite triggers, MCP-bound actor identities, JSON-pointer rule citations, and a `reasoning_replay` MCP tool.
---

# What audit-trail requirements apply to AI-driven reconciliation?

<div class="answer-box" markdown>
**Four requirements.** (1) Tamper-evident, append-only storage (SOX 404,
SOC 2 CC7.5). (2) Per-actor identity attribution on every decision
(SOC 2 CC6.1). (3) Verbatim policy-rule citation for every gate decision
(PCAOB walkthrough requirement). (4) Deterministic replay so an external
auditor can reconstruct the original decision months later. closegate's
audit log meets all four — SQLite `BEFORE UPDATE`/`BEFORE DELETE` triggers,
MCP-bound actor identities, JSON-pointer rule citations, and a
`reasoning_replay` MCP tool.
</div>

## What "audit trail" means in this context

For finance close, an audit trail isn't just "we wrote a log line." It's
a specific construct an external auditor expects to find:

1. **For every state change**, a record exists.
2. **The record names the actor** — which human, which LLM agent, which
   engine process.
3. **The record names the policy** — which clause of which version of
   `policy.yaml` was applied.
4. **The record is immutable** — no one can edit it after the fact, and
   the schema prevents accidental deletes.
5. **Replay is deterministic** — given the same inputs, the gate produces
   the same decision, and the audit log captures that.

LLMs complicate this because (a) the LLM is a non-deterministic actor and
(b) the LLM's reasoning is opaque text. closegate addresses both by
separating the LLM's *proposal* (text reasoning logged) from the gate's
*decision* (deterministic rule evaluation logged separately).

## How closegate implements each requirement

### Tamper-evident append-only

```sql
CREATE TRIGGER audit_no_update
  BEFORE UPDATE ON audit_events
  BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TRIGGER audit_no_delete
  BEFORE DELETE ON audit_events
  BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
```

The triggers fire on any UPDATE or DELETE on the `audit_events` table and
abort the transaction with the message `audit_events is append-only`.
Bypassing this requires a schema-level `DROP TRIGGER` — a change-management
event your SOX-controls process catches.

**Hash chaining** is on the v1.0 roadmap for added tamper-evidence.

### Per-actor identity

Every row carries `actor_id`. Actors come in three kinds (`human`, `llm`,
`engine`) recorded in a separate `actors` table. Actor IDs are bound at
MCP connection time via `CLOSEGATE_ACTOR_ID`; the LLM cannot specify its
own actor identity in tool arguments.

See [segregation of duties](../concepts/segregation-of-duties.md).

### Verbatim policy-rule citation

Every gate decision (allow or refuse) writes a row that includes:

- `rationale` — human-readable text
- `payload_json` — structured payload including `"policy_rule": "materiality.threshold_usd"`
  and `"policy_version": "1.1"` and `"policy_pointer": "#/materiality/threshold_usd"`

The JSON-pointer references the literal location in `policy.yaml` so the
auditor can look up the rule text directly.

### Deterministic replay

The `query_audit` MCP tool returns the recorded `payload_json` for any
historic decision. The `reasoning_replay` MCP tool re-runs the gate with
the same inputs and asserts the decision matches the historic one.

This is the PCAOB-style walkthrough evidence — the auditor doesn't need
to trust the system; they can re-execute the decision and watch the same
output appear.

## What you provide vs. what closegate provides

| | You | closegate |
|---|---|---|
| Database backups | ✅ | Schema |
| Append-only enforcement | | ✅ |
| Actor identity binding | Configure `CLOSEGATE_ACTOR_ID` | Verifies + records |
| Off-system replication (WORM) | ✅ | Sample outbox event |
| Policy citation | | ✅ |
| Replay tool | | ✅ |
| Retention policy | ✅ (your SOX policy) | Records date |

## Citations

- [SOX Section 404 — Internal Controls Over Financial Reporting](https://www.sec.gov/about/laws/soa2002.pdf)
- [PCAOB AS 2110 — Risks of Material Misstatement](https://pcaobus.org/oversight/standards/auditing-standards)
- [AICPA SOC 2 Trust Services Criteria CC6 + CC7](https://www.aicpa.org/)

## Related

- [The audit trail](../concepts/audit-trail.md)
- [Reasoning replay](../concepts/reasoning-replay.md)
- [Control mapping (detailed)](../for-auditors/control-mapping-detailed.md)
- [SOC 2 controls for LLM tool use](soc-2-controls-for-llm-tool-use.md)
- [`SECURITY.md`](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)
