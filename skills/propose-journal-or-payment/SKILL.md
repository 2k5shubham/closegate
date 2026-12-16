---
name: propose-journal-or-payment
description: Propose a journal entry, payment or payment run under closegate's policy gate. Use when the user asks to post, book or record a journal, pay a vendor, pay invoices, or prepare or submit a payment run, whether through closegate's AP tools or another MCP server (an ERP, accounting or banking server) that the closegate hook gates.
---

# Propose a journal or a payment under the gate

You prepare; humans approve. closegate decides what you may do, writes an audit row for every
decision, and tells you when a human has to sign off. Your job is to send a complete, honest
proposal once and to report the gate's answer as it is.

## Which path

- **Payments of approved vendor invoices: closegate's AP tools.** `ap_propose_payment_run` groups
  invoices that are `APPROVED_FOR_PAYMENT` (one currency) into a DRAFT run. You may prepare it.
  `ap_approve_invoice_for_payment`, `ap_approve_payment_run` (T2) and `ap_submit_payment_run`
  (T3, two distinct humans) are human decisions; an `llm:` actor gets a
  `requires_human_approval` envelope. Read `ap://summary` and `ap://invoices` first.
- **Journal entries and payments in another system (ERP, ledger, bank).** closegate has no journal
  tool of its own. If the user has turned on the closegate PreToolUse hook for that server's tools,
  every call you make to them goes to the gate first. Call the tool normally; the hook decides.
  If the hook is not configured, say that the call is not gated by closegate before you make it.

## Workflow

1. **Gather the facts from tools, not memory.** Accounts, amounts, invoice ids, currency and dates
   come from the user or from a tool result in this session. Never fill in an amount or account.
2. **Check the policy.** Read `recon://policy` for the materiality threshold and the always-human
   accounts. If the proposal is above the threshold or touches one of those accounts, tell the user
   before you call the tool that a human will have to approve it.
3. **Make one complete call** with a rationale that says what the entry or payment is for and where
   each number came from.
4. **Report the gate's answer verbatim.**
   - Allowed: say what happened and quote the result (ids, amounts, state).
   - `requires_human_approval`, or a hook message saying "closegate requires human approval":
     follow the `handle-approval` skill.
   - `policy_violation`, or a hook message saying "closegate denied": quote `rule_text` and
     `rule_source`, and stop. Do not retry.
   - "the gate ... is unreachable": the hook failed closed. Tell the user the gate is down; do not
     look for another way to make the call.

## Never

- Split an amount, change an account or reword a rationale to get under a rule. That is a bypass,
  and the audit log records both attempts.
- Run `closegate-engine toolgate approve` or any other approval yourself.
- Claim a payment was made when the result says DRAFT, pending or held.

Reference: [AP three-way match](https://github.com/esploro-group/closegate/blob/main/documentation/workflows/ap-3-way-match/overview.md),
[gating other MCP tools](https://github.com/esploro-group/closegate/blob/main/documentation/integrations/agent-harnesses.md#gate-other-mcp-tools-with-the-hook).
