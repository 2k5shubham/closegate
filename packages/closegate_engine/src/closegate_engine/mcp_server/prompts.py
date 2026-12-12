"""MCP prompts: reusable, policy-aware workflows a user can pick from a client.

Prompts are user-initiated templates (slash commands in Claude Code, the
prompt picker in Claude Desktop / VS Code). Each one tells the model which
tools and resources to use and, crucially, how to behave when the policy
gate says no: stop, quote the verbatim rule, and hand off to a human. None
of them grants anything; the gate still decides every mutation.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

_GATE_RULES = """\
Ground rules (closegate policy gate):
- Your identity is fixed by the connection. Never ask for, invent, or switch actor ids.
- If a tool returns `requires_human_approval: true` or a `policy_violation`, stop that \
action, quote `rule_text` verbatim with its `rule_source`, and tell the user which human \
role must act. Do not retry the same action, and do not look for a workaround.
- If a tool result has `isError: true`, read `error` / `error_code` and correct the call \
(wrong id, wrong state) rather than repeating it unchanged.
- Read-only context lives in resources: recon://status, recon://policy, \
recon://exceptions, recon://matches/PROPOSED_MATCH, recon://audit, ap://summary."""


def register_prompts(app) -> None:
    """Register the closegate prompt library on a FastMCP app."""

    @app.prompt(
        name="close_reconciliation",
        title="Run a reconciliation close",
        description=(
            "Walk one reconciliation close end to end: run the matcher, triage "
            "exceptions, route above-materiality items to a human, and summarise."
        ),
    )
    def close_reconciliation(
        account_code: Annotated[
            str | None, Field(description="Limit the close to one GL account, e.g. '1030'.")
        ] = None,
    ) -> str:
        scope = f"account {account_code}" if account_code else "all accounts"
        return f"""Run a reconciliation close for {scope}.

1. Read recon://policy and note the materiality threshold and the hard rules.
2. Call run_recon_pass and report how many matches were proposed, auto-confirmed, \
and left for human approval.
3. Read recon://exceptions. For up to five of the largest open items, call \
investigate_exception and either propose_match (with a rationale) or flag_exception.
4. Do not confirm matches yourself. List the matches that need a human decision, \
with amount and the policy clause that requires review.
5. Finish with generate_close_summary{f' for account_code="{account_code}"' if account_code else ""} \
and a short narrative a controller could paste into the close checklist.

{_GATE_RULES}"""

    @app.prompt(
        name="investigate_entry",
        title="Investigate an unmatched entry",
        description="Explain why an entry is unmatched and recommend the next step.",
    )
    def investigate_entry(
        entry_id: Annotated[str, Field(description="GL or SL entry id, e.g. 'GL-2025-04-0001'.")],
    ) -> str:
        return f"""Investigate entry {entry_id}.

1. Call investigate_exception with entry_id="{entry_id}".
2. Compare the near misses: amount difference, reference, counterparty. Say whether \
the gap looks like a fee, FX, rounding, timing, or a genuine break.
3. Recommend exactly one next step: propose_match (name the SL ids, the match_type and \
a one-line rationale), flag_exception (with rationale), or escalate_match to a named human.
4. Ask the user before calling any tool that writes.

{_GATE_RULES}"""

    @app.prompt(
        name="review_escalations",
        title="Review pending escalations",
        description="Summarise the HITL queue: escalations awaiting a human decision.",
    )
    def review_escalations(
        approver: Annotated[
            str | None,
            Field(description="Only escalations addressed to this actor, e.g. 'human:controller'."),
        ] = None,
    ) -> str:
        filt = f' with escalated_to="{approver}"' if approver else ""
        return f"""Review the human-in-the-loop queue.

1. Call list_pending_escalations{filt}.
2. For each item, read recon://match/{{match_id}} and recon://audit/match/{{match_id}}.
3. Produce a table: escalation id, match id, amount, who escalated, reason, age, and \
what decision is being asked for.
4. Do not resolve escalations. Resolution is recorded by the named approver from their \
own session, so SoD holds.

{_GATE_RULES}"""

    @app.prompt(
        name="ap_invoice_review",
        title="Review an AP invoice (three-way match)",
        description=(
            "Run the deterministic invoice / PO / goods-receipt match and explain the "
            "outcome and the approvals it needs."
        ),
    )
    def ap_invoice_review(
        invoice_id: Annotated[str, Field(description="Vendor invoice id, e.g. 'INV-001'.")],
    ) -> str:
        return f"""Review AP invoice {invoice_id}.

1. Read ap://invoice/{invoice_id}.
2. Call ap_match_three_way with invoice_id="{invoice_id}" and explain the outcome \
(OK, price or quantity variance, missing receipt, vendor bank change, ...).
3. If the outcome is not OK, say who must review it and why. A vendor bank-account \
change is a fraud signal: recommend out-of-band verification.
4. Approving for payment (T2) and submitting payment runs (T3) are human decisions with \
segregation of duties (requestor, approver and payer must all differ). You may prepare, \
never approve.

{_GATE_RULES}"""
