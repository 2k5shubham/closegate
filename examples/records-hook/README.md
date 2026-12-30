# Records-management tool-gate example (voicegate)

The [harness-hook example](../harness-hook/) puts the tool-call gate in front
of an agent's tool calls. This example puts the same gate in front of a
service's own sensitive actions: voicegate, a call-recording system, asks
closegate before it deletes a recording job, exports a bundle, or releases a
legal hold. There is no agent and no hook script — the service POSTs to
`POST /gate/tool-call` itself and only runs the action when the gate allows
it.

## What this example shows

- **A non-agent caller.** Each payload carries `harness: "voicegate"`, and
  the actor travels in the `X-Actor-Id` header, never in the body:
  `service:voicegate-api` when the service itself is acting, or
  `human:reviewer-1` when a person asked for the action. A `service:` actor
  can ask the gate for a decision; it cannot call closegate's MCP tools or
  approve anything.
- **Reads pass, records actions are held.** `voicegate.read_transcript` is
  `effect: read` and is allowed. `voicegate.delete_job`,
  `voicegate.export_bundle` and `voicegate.release_hold` are `effect: write`
  with `require_approval: true`, so every one is held for a human, whatever
  the job size.
- **Anything unlisted is blocked.** The trailing `voicegate.*` entry is
  `effect: deny`, so a new voicegate action is refused until someone adds it
  to the map on purpose.
- **Segregation of duties.** The approver must not be the person who asked.
  In `e2e.sh` the deletion is requested as `human:reviewer-1`;
  `toolgate approve` as `human:reviewer-1` is refused, `human:reviewer-2`
  approves, and the identical retry is then allowed exactly once — a second
  retry is held again, because an approval covers one call with the exact
  arguments and requesting actor, and expires after 24 hours.
- **Every decision is audited.** Allows, holds, the denial and the approval
  are `TOOL_CALL_*` rows in the append-only `audit_events` table, with the
  actor, the action and the reason. The script checks them.

## Where this relies on the caller

Be plain about the boundary: the gate trusts the `X-Actor-Id` it receives.
Nothing here authenticates that the request really came from voicegate, or
that `human:reviewer-1` is really the person who asked — voicegate reports
the actor, and closegate records what it was told. If voicegate (or anything
that can reach the gate) reports the wrong actor, segregation of duties is
only as strong as that report: a caller that could assert any `human:` id
could ask as one person and approve as another. Run the gate where only the
service can reach it, set `CLOSEGATE_MCP_AUTH_TOKEN` (or put an
authenticating proxy in front) so the service proves itself with a bearer
token, and have the service derive the `human:` id from its own authenticated
session, never from request input. Per-person authentication on this route is
tracked in [#54](https://github.com/esploro-group/closegate/issues/54) and
[#55](https://github.com/esploro-group/closegate/issues/55).

The gate also only decides; it does not run or block the action itself.
voicegate must fail closed: if the gate is unreachable, answers with a
decision it does not understand, or says anything other than `allow`, the
action does not run. `e2e.sh` checks the unreachable case last.

## Run locally

No API key or network access is needed:

```bash
uv run closegate-engine toolgate check examples/records-hook/tool-gate.yaml
bash examples/records-hook/e2e.sh
```

The script starts the gate on a free loopback port with a throwaway
database, sends `payloads/read-transcript.json` (allowed),
`payloads/delete-job.json` (held, then approved by a different human and
allowed once), `payloads/export-bundle.json` (held) and
`payloads/unknown-action.json` (denied), checks the audit rows, stops the
gate, and verifies the next call fails closed.
