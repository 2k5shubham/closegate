# closegate

**The policy chokepoint for finance AI agents.**

closegate is open-source software that lets US finance teams put AI agents in
front of close, reconciliation, and AP cycles **without losing the controls
their auditors depend on**.

## Pick your path

<div class="grid cards" markdown>

- :material-cash-multiple: **I run a finance team**

    Start here. Plain-English overview of what closegate is, why it matters,
    and what changes for your team.

    [:octicons-arrow-right-24: For finance teams](for-finance-teams/what-is-closegate.md)

- :material-account-tie: **I'm the CFO**

    Pitch deck, ROI calculator, budget-justification template, and a
    risk-register impact summary.

    [:octicons-arrow-right-24: For CFOs](for-cfos/pitch-deck.md)

- :material-shield-check: **I'm the auditor**

    One-page summary of the controls closegate enforces, with citations to
    SOC 2 / NIST AI RMF / PCAOB / SOX 404.

    [:octicons-arrow-right-24: For auditors](for-auditors/one-pager.md)

- :material-code-tags: **I'm a developer**

    Architecture at a glance, the developer hooks, and how to add your own
    workflow / matcher / ingestion adapter.

    [:octicons-arrow-right-24: For engineers](for-engineers/architecture-at-a-glance.md)

</div>

## What's actually here

- **The policy gate** — a single chokepoint every state-changing tool call
  passes through. Tier-routes by reversibility (T0 read-only, T1 reversible,
  T2 above-materiality requires HITL, T3 irreversible requires dual-HITL).
- **An append-only audit log** — verbatim policy rule text on every blocked
  event, with JSON-pointer source.
- **HITL approval envelopes** — LLM proposes; human confirms via a different
  actor identity. SoD enforced server-side.
- **Seven declarative state machines** for match, approval, workflow run,
  agent session, ingestion job, exception, and period close.
- **Decimal end-to-end** — money never touches a `float`. ISO 4217 + crypto
  registry. Boundary-only rounding (`ROUND_HALF_EVEN` default,
  `ROUND_HALF_UP` IRS adapter).
- **Per-entity timezone + calendar policy** — US Federal/NYSE/SIFMA, UK BACS,
  EU TARGET2, JP, India. Multi-tz close-window overlap detection as a
  first-class signal.
- **Four synthetic seed packs** — B2B SaaS, generic mid-market, multi-entity
  holdco, payments fintech. Deterministically generated; usable for pilot
  pipelines that don't expose real data.
- **An eval harness** — matching accuracy, policy enforcement, adversarial
  robustness, latency. Continuous evaluation as a SOC 2 monitoring control.

See the [project README](https://github.com/closegate/closegate/blob/main/README.md)
for installation and the [roadmap](about/roadmap.md) for what's next.
