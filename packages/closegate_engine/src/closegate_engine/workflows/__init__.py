"""Workflow packages built atop the closegate_engine substrate.

A *workflow* is a self-contained reference application: domain models +
matchers + MCP tools + an agent skill, all sharing the policy gate,
audit log, and tier model from `closegate_policy`. The reconciliation
workflow is implicit in the engine root (M0); the second reference
workflow lives here under `ap_three_way` (M3 — alpha).

Adopters building their own workflow (AR cash app, vendor onboarding,
sales tax, etc.) follow the same pattern: a new sub-package with
``models.py`` + ``matchers.py`` + ``tools.py`` + ``skill.md``, all
registered with the policy gate's tier model.

Shipped:

- ``closegate_engine.workflows.ap_three_way`` — Accounts Payable
  3-way match (PO ↔ Invoice ↔ Goods Receipt). M3 alpha; the gate's
  Segregation-of-Duties demonstration is "requestor ≠ approver ≠ payer".
"""
