# ADR 0002 — Single policy chokepoint

**Status**: Accepted (Phase 1)

## Context

The override policy and hard rules from the spec must be enforced for every
state mutation. Two approaches:

- **Distributed.** Each tool handler / endpoint checks the rules it cares
  about.
- **Centralized.** A single `Policy.gate(action, match, actor, ...)`
  function that every mutation passes through.

## Decision

Centralized. `engine/policy.py:Policy.gate()` is the only place the rules
live. Every state mutation in the codebase — whether triggered by the MCP
server, the FastAPI agent, the CLI, or the eval harness — reaches
`ReconciliationService` (which always calls `gate()` before mutating state
and writing audit).

There is no second mutation API.

## Consequences

### Positive

1. **Reviewer can read it in one sitting.** ~80 lines of branching logic;
   policy violations are obvious from the code.
2. **Tests can be exhaustive.** `tests/test_policy_gate.py` covers every
   cell of `action × actor.kind × match.source × amount × account` in 26
   cases. If a rule is missed in code, a test catches it.
3. **Adversarial robustness comes for free.** No prompt can change the
   gate's behavior because the gate doesn't read prompts. The LLM can
   call any tool it wants; the gate decides what happens.
4. **New rules go in one place.** Per-account thresholds, time-based
   restrictions, role-based permissions — all extend the gate; no
   refactor across handlers.

### Negative

- **The gate is one big switch.** Refactoring it later (e.g. into separate
  rule classes) is a non-trivial change. We accept this; the ratio of
  rule-clarity to abstraction-cost is right at this size.
- **Service methods are thicker.** `confirm_match` has the transactional
  + audit-row + state-write boilerplate. We accept this; the boilerplate
  is the same shape across methods and is what makes audit row + state
  change atomic.

## How to add a new rule

1. Add a `PolicyReason` enum value in `policy_clauses.py`.
2. Add a clause entry to `build_policy_clauses()` with verbatim spec text
   and a JSON-pointer source.
3. Add the check to `Policy.gate()`, ordered so more-restrictive rules
   come first.
4. Add cells to `tests/test_policy_gate.py` covering the new cases.

The new rule is enforced everywhere the moment it's in `gate()`.
