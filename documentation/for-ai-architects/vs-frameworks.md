---
title: closegate vs LangGraph, Mastra, ag2, and homegrown gates
description: When to use closegate alongside LangGraph or Mastra, when to write your own gate, and what closegate replaces in a typical finance-agent stack.
---

# closegate vs other frameworks

<div class="answer-box" markdown>
closegate is **not** a competitor to LangGraph, Mastra, ag2, or LangChain.
It's the policy chokepoint that sits *between* those orchestration
frameworks and your systems of record. If you're building a finance agent
on any of them, closegate is what stops the agent from doing something the
audit committee would regret.
</div>

## The mental model

| Layer | What it does | Examples |
|---|---|---|
| **LLM** | Generates text + tool calls | Claude, GPT, Gemini, Llama |
| **Agent framework** | Orchestrates the LLM loop | LangGraph, Mastra, ag2, Claude Agent SDK |
| **Tool surface** | Exposes callable operations | MCP servers, function-calling, OpenAI Apps SDK |
| **Policy chokepoint** | Refuses unsafe calls server-side | **closegate** |
| **Systems of record** | The data being acted on | NetSuite, QuickBooks, Stripe, your GL |

closegate is the second-to-last layer. It's compatible with all the others.

## closegate vs LangGraph

| | closegate | LangGraph |
|---|---|---|
| Role | Policy gate + audit + HITL | Agent orchestration |
| Substrate | Python MCP server | Python state machine |
| Audit | Append-only SQLite + verbatim policy citation | Checkpoint store (replayable but not tamper-evident) |
| HITL | Server-side actor-identity enforcement | Interrupt + resume |
| Use both? | **Yes.** [`templates/langgraph-recon/`](https://github.com/esploro-group/closegate/tree/main/templates/langgraph-recon) shows the pattern. |

**Use closegate when:** you need a tamper-evident audit log, SoD enforcement
that can't be bypassed by prompt injection, or policy.yaml-driven rule
changes that don't require a code deploy.

**Use LangGraph alone when:** the agent is internal-only, the actions are
all reversible, and an auditor will never need to replay decisions.

## closegate vs Mastra

| | closegate | Mastra |
|---|---|---|
| Role | Policy gate + audit + HITL | Agent + workflow orchestration |
| Substrate | Python MCP server | TypeScript |
| Audit | Append-only SQLite + verbatim policy citation | Run logs (replayable but not append-only) |
| HITL | Server-side actor-identity enforcement | Workflow pause |
| Use both? | **Yes.** [`templates/mastra-recon/`](https://github.com/esploro-group/closegate/tree/main/templates/mastra-recon) shows the pattern. |

**Use closegate when:** Same as LangGraph above. Mastra in front of
closegate gets you both — TypeScript orchestration with Python-side
policy enforcement.

**Use Mastra alone when:** prototyping, no audit committee yet, or the
agent is consumer-facing (not finance).

## closegate vs ag2 (formerly AutoGen)

| | closegate | ag2 |
|---|---|---|
| Role | Policy chokepoint | Multi-agent orchestration |
| Strength | Single-call gate decisions | Agent-to-agent conversations |
| Use both? | Yes — ag2 agents call MCP tools, closegate gates them. |

ag2 is best when you have multiple specialized agents talking to each other
(e.g. a controller agent + an AP clerk agent + an auditor agent). closegate
sits *under* that conversation, enforcing what any of them can actually
*do* against the database.

## closegate vs Claude Agent SDK

| | closegate | Claude Agent SDK |
|---|---|---|
| Role | Policy chokepoint | Anthropic-native agent harness |
| Lock-in | None (any MCP client) | Anthropic-specific |
| Use both? | Yes — the SDK has native MCP support; closegate is a server. |

The Claude Agent SDK is the tightest Anthropic-flavored integration; closegate
plugs in as an MCP server. If you're all-in on Anthropic, this is the
shortest path to a working finance agent.

## closegate vs a homegrown gate

This is the real decision most teams face. You *could* write your own gate:

```python
def my_gate(tool_name, args, actor):
    if tool_name == "confirm_match" and is_above_materiality(args):
        if not is_human(actor): return Deny("HITL required")
        if actor.id == get_proposer(args["match_id"]): return Deny("SoD")
    return Allow()
```

What you give up:

- **The rule citation discipline.** Auditors want to see *which clause* of
  *which policy version* applied. closegate emits this on every decision.
- **The migration framework.** When you change the rule, how do existing
  policy.yaml files upgrade? closegate ships codemods for this.
- **The eval harness.** Four dimensions, working out of the box, with
  baselines and statistical-parity drift detection.
- **The adversarial probe corpus.** ~30 prompt-injection probes the
  community has been writing against finance agents since 2025.
- **The audit-log triggers.** Append-only via SQLite triggers, not just
  "don't write DELETE statements." Catches the accidents and the malice.
- **The state-machine primitives.** 7 declarative FSMs with invariants
  checked at construction time.

You also give up the *interoperability* — every framework integration
above is one config file away with closegate. With your own gate, every
integration is a new bespoke wiring exercise.

**Build your own gate when:** your domain is finance-adjacent but not
finance (e.g. healthcare, defense), your control matrix is materially
different, or you have specific compliance requirements (HIPAA, ITAR) that
closegate doesn't model.

**Use closegate when:** the [control mapping](../for-auditors/control-mapping-detailed.md)
matches your audit needs (SOC 2, SOX 404, NIST AI RMF, PCAOB) and you'd
otherwise be writing what closegate already wrote.

## Decision matrix

| Your situation | Pick |
|---|---|
| Python stack, complex multi-step closes, audit committee | LangGraph + closegate |
| TypeScript / Next.js stack, embedded in a web app | Mastra + closegate |
| Anthropic-first, single-agent loop | Claude Agent SDK + closegate |
| Multi-agent conversation pattern | ag2 + closegate |
| Existing LangChain code, migrating | LangChain + closegate (then migrate to LangGraph) |
| Tightest control over every byte | Raw MCP client + closegate |
| Non-finance domain | Build your own gate (read closegate for inspiration) |

## Related

- [Integration patterns](integration-patterns.md) — concrete wiring code for each framework
- [MCP as contract](mcp-as-contract.md) — why MCP is the right glue
- [Policy gate pattern](policy-gate-pattern.md) — the design principles you'd reimplement
- [Templates](https://github.com/esploro-group/closegate/tree/main/templates) — working LangGraph + Mastra examples
