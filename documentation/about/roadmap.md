---
title: closegate roadmap — what ships next
description: Summary of the closegate roadmap for finance teams — controls that match the docs, one gate for every action, then journal entries and third-party MCP servers.
---

# Roadmap

<div class="answer-box" markdown>
**The closegate roadmap lives on GitHub.** The
[milestones](https://github.com/esploro-group/closegate/milestones) and the
[roadmap board](https://github.com/orgs/esploro-group/projects/1) are the source of truth, and
[`ROADMAP.md`](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md) explains them. This
page is the short version for finance teams.
</div>

## Where we are

closegate is **alpha**. The reconciliation workflow runs end to end and the AP three-way match is
alpha. One gap matters for anyone evaluating it: the engine takes its thresholds from
`matching_spec.json` rather than `policy.yaml`
([#20](https://github.com/esploro-group/closegate/issues/20)), which is in the first milestone. The
other early gap is closed: an LLM actor now needs a human to confirm above-materiality matches and
fuzzy or many-to-one matches ([#2](https://github.com/esploro-group/closegate/issues/2)).

## What's next, in order

1. **0.2: controls that match the docs.** Close the two gaps above, publish installable packages and
   container images, and deploy this documentation site.
   [Milestone](https://github.com/esploro-group/closegate/milestone/1).

2. **0.3: one gate for every action.** Every control (reconciliation, invoice approval, payment
   runs) is decided by the same policy gate; each decision records the policy version it used; a
   controller can test a policy change and see which past decisions it would have changed before
   approving it; and closegate can read entries from a real accounting system.
   [Milestone](https://github.com/esploro-group/closegate/milestone/2).

3. **Later: beyond reconciliation and AP.** A journal entry review workflow with period close, a
   Postgres storage option, and a way to put the gate in front of other MCP servers your agents use.
   [Milestone](https://github.com/esploro-group/closegate/milestone/3).

## How to influence the roadmap

Open a [GitHub issue](https://github.com/esploro-group/closegate/issues) with your use case, the
smallest change that would help, and what you have already considered. If you work in finance, audit
or compliance, the domain review in
[#13](https://github.com/esploro-group/closegate/issues/13) and the
[RFC on LLM actors](https://github.com/esploro-group/closegate/discussions/17) are the most useful
places to comment: they decide how the controls behave by default.

## How decisions get made today

The maintainer decides, after discussion in the open: design questions go to
[GitHub Discussions](https://github.com/esploro-group/closegate/discussions) first, and changes to
the `policy.yaml` schema go through the RFC process in the repository.
