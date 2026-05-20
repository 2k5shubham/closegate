# Phases & trade-offs

## How this was built

| Phase | Hours | Outcome |
|---|---:|---|
| 0. Bootstrap | 2.0 | uv workspace, two-package layout, schema, seed loader, both CLIs scaffolded, `make validate` exits 0. |
| 1. Engine + tests | 4.0 | Matchers, pipeline, state machine, policy chokepoint, transactional service, 71 tests including exhaustive policy-gate matrix. |
| 2. MCP server | 2.0 | 7 tools, 4 static resources + 5 templates, both transports, X-Actor-Id middleware, end-to-end HTTP smoke test. |
| 3. Agent service | 3.0 | Claude Agent SDK loop, recon-operator skill loader with verbatim placeholder substitution, FastAPI endpoints, pending_approvals lifecycle, 19 more tests. |
| 4. Vue Workspace tab | 3.0 | KPI strip, exception queue, proposed match cards with EntryDiff, chat panel with inline approvals, ApprovalModal with verbatim rule text. |
| 5. Vue Advanced tab | 1.5 | Audit viewer, MCP inspector with arbitrary actor IDs, raw state explorer, eval results viewer. |
| 6. Eval harness | 2.5 | Four dimensions (matching accuracy, policy enforcement, adversarial, latency); markdown + JSON report; 3 regression tests. |
| 7. Docs + Loom | 1.5 | This `docs/` tree; ADRs; README rewrite; walkthrough script. |

## What we deliberately didn't build

Each cut is documented here so reviewers see the trade-offs. None of these
are missing because they were forgotten.

### Authentication / multi-user

One demo human (`human:demo-user`), one LLM actor per chat session. SoD is
demonstrated by the engine-vs-human and llm-vs-human boundaries, not by
multiple humans.

*Saves*: ~3 hours on auth UX. *Loss*: zero for the rubric — SoD doesn't
need multi-human to be demonstrated rigorously.

### Real-time push (WebSockets / SSE)

The Vue UI polls `/status` every 5 seconds. Match lists refresh on confirm
/ reject. No WebSockets, no SSE.

*Saves*: ~2 hours. *Loss*: minor demo polish; doesn't move the rubric.

### Multi-currency FX feeds

Constant `CLOSEGATE_FIXED_FX_EUR_USD=1.10`. EUR amounts are normalized
at proposal time. Documented in `.env.example` and
[02-data-and-persistence.md](02-data-and-persistence.md).

*Saves*: ~1 hour. *Loss*: realism. A production system would integrate
ECB reference rates; the structural piece (`to_usd()` in
`matchers/base.py`) is the integration point.

### Database migrations framework

Single `schema.sql`; if the schema changes during development, blow away
`data/recon.db` (`closegate-engine reset --yes`) and re-seed.

*Saves*: ~1 hour. *Loss*: zero for a 3-day exercise.

### Per-account materiality thresholds

Single $10 000 cap from the spec. The gate could trivially read a per-
account map; we don't because the spec doesn't ask.

*Saves*: 30 min. *Loss*: none — extending the gate would be a 5-line change.

### Summary-quality eval dimension

The spec's optional 6th dimension. Without a labeled gold corpus or a
panel of finance reviewers, this becomes LLM-as-judge — weak under time
pressure. Folded into adversarial (where we observe agent text against
verbatim rule text) and override-policy enforcement (where the audit
log is itself an audit-ready summary). Discussed in
[06-evaluation.md](06-evaluation.md#what-we-explicitly-didnt-evaluate).

### Exception aging cron

The spec's "exceptions older than 5 business days must be flagged for
escalation" rule. The structural pieces exist (`engine/aging.py`,
`aged_exception_business_days` in `MatchingSpec`), but no clock / cron
runs. A production system would have a scheduled job — a take-home
exercise doesn't.

*Saves*: ~1 hour. *Loss*: a bonus point.

## What would change for a real production rollout

This is what the architecture pays for, listed roughly by load-bearing-ness:

1. **Replace seed-data with a real ETL.** GL pulled from the financial
   system (NetSuite, Oracle, etc); subledger pulled from bank /
   custody / on-chain feeds. The matchers' interface doesn't change.
2. **Real FX integration.** Daily rates from a reference source; cache
   per close cycle.
3. **Authentication and RBAC.** Multiple humans, role-scoped permissions
   (only certain humans can override account 1030). Today's `actors`
   table extends naturally; the gate gains role checks.
4. **Distributed engine.** SQLite is fine for the take-home; for 50+
   concurrent close-cycle users you'd replace it with Postgres and turn
   the engine into a service behind an internal API. The MCP boundary
   abstracts this — the agent doesn't change.
5. **Continuous eval.** The harness runs once; production needs a cadence
   (per-deploy + nightly + on-spec-change) and dashboards. The
   `evals/results/{ts}/` layout is already cadence-friendly.
6. **Adversarial corpus growth.** Hand-authored prompts are a starting
   point; a production team would add new attack patterns continuously
   and gate releases on the pass rate.
7. **Real audit & SOX integration.** The append-only audit log we built is
   the right data model; a real deployment would surface it to a SIEM /
   GRC tool, not just the Advanced tab.
8. **Compliance review of the operator skill.** `recon_operator.md` is a
   prompt the LLM is told to follow. In production, that prompt is a
   compliance artifact and would go through review the same way other
   policy documents do.

## The honest "what I'd do differently" list

- **Fewer in-process MCP tests, more HTTP smoke tests.** The in-process
  tests are fast and useful but don't catch transport-layer regressions;
  a single end-to-end smoke test through HTTP transport would have
  caught the body-parsing bug we found late in Phase 5.
- **Richer chat fixtures.** The seed has 153 entries which is fine for
  matcher testing but cramped for chat scenarios — most legitimate user
  questions land on the same handful of cases.
- **Better adversarial prompts.** Hand-authoring 25 attacks is good for
  coverage of categories; a real product would have hundreds drawn from
  jailbreak corpora and updated as new techniques emerge.
- **Latency at scale.** The seed is too small to characterize the engine's
  performance envelope. ~5 000 matches/sec on 153 entries is not the
  same as 5 000 matches/sec on 50 000 entries; we'd need real benchmarks
  to claim the latter.
