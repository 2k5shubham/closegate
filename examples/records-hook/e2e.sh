#!/usr/bin/env bash
# End-to-end check of the tool-call gate in front of a non-agent caller.
#
# Starts `closegate-engine mcp serve --transport http` on a free loopback port
# with the example tool-gate map, then plays voicegate: it POSTs each payload
# in payloads/ straight to /gate/tool-call with `harness: "voicegate"` and an
# X-Actor-Id of `service:voicegate-api` (the service itself) or
# `human:reviewer-1` (the person who asked for the deletion). The held
# deletion cannot be approved by reviewer-1, is approved by a different
# human, and the identical retry is then allowed exactly once. Finally it
# checks the audit rows and that a stopped gate fails closed. No API key or
# network access is needed.
#
# Exit codes mirror the PreToolUse hook's: 0 when the gate allows the action,
# 2 when it is held, denied, or the gate cannot be reached.
#
#   examples/records-hook/e2e.sh
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HERE="$REPO/examples/records-hook"
WORK="$(mktemp -d)"
PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
ENGINE=(uv run --project "$REPO" --frozen closegate-engine)

export CLOSEGATE_DB_PATH="$WORK/recon.db"
export CLOSEGATE_TOOL_GATE_MAP="$HERE/tool-gate.yaml"
GATE_URL="http://127.0.0.1:$PORT"

"${ENGINE[@]}" mcp serve --transport http --port "$PORT" >"$WORK/gate.log" 2>&1 &
GATE=$!
trap 'kill $GATE 2>/dev/null || true; rm -rf "$WORK"' EXIT
for _ in $(seq 60); do
  curl -fsS "$GATE_URL/healthz" >/dev/null 2>&1 && break
  sleep 0.5
done

LAST_REQUEST_ID=""
gate() {  # gate <payload name> <actor> <expected exit code> <expected decision>
  local rc=0 out decision reason
  if out="$(curl -fsS -X POST "$GATE_URL/gate/tool-call" \
      -H 'Content-Type: application/json' -H "X-Actor-Id: $2" \
      --data-binary "@$HERE/payloads/$1.json" 2>"$WORK/err")"; then
    read -r decision reason LAST_REQUEST_ID <<<"$(printf '%s' "$out" | python3 -c '
import json, sys
a = json.load(sys.stdin)
print(a["decision"], a["reason"], a.get("request_id") or "-")')"
    [ "$decision" = "allow" ] || rc=2
  else
    decision="unreachable"; reason="$(head -c 200 "$WORK/err")"; LAST_REQUEST_ID="-"; rc=2
  fi
  printf '%-16s %-22s exit %s  %s (%s)\n' "$1" "$2" "$rc" "$decision" "$reason"
  [ "$rc" = "$3" ] || { echo "FAIL: expected exit $3"; exit 1; }
  [ "$decision" = "$4" ] || { echo "FAIL: expected decision $4"; exit 1; }
}

echo "== gate up at $GATE_URL"
gate read-transcript service:voicegate-api 0 allow
gate delete-job human:reviewer-1 2 requires_human_approval
RID="$LAST_REQUEST_ID"
gate export-bundle service:voicegate-api 2 requires_human_approval
gate unknown-action service:voicegate-api 2 deny

echo "== the requester cannot approve their own deletion ($RID)"
if CLOSEGATE_ACTOR_ID=human:reviewer-1 "${ENGINE[@]}" toolgate approve "$RID" \
    --rationale "Approving my own deletion request" >"$WORK/self-approve.log" 2>&1; then
  echo "FAIL: self-approval was accepted"; exit 1
fi
cat "$WORK/self-approve.log"

echo "== a different human approves $RID"
CLOSEGATE_ACTOR_ID=human:reviewer-2 "${ENGINE[@]}" toolgate approve "$RID" \
  --rationale "Retention period expired; legal hold checked and clear"
gate delete-job human:reviewer-1 0 allow
gate delete-job human:reviewer-1 2 requires_human_approval

echo "== audit rows"
python3 - "$CLOSEGATE_DB_PATH" <<'PY'
import json, sqlite3, sys

cx = sqlite3.connect(sys.argv[1])
rows = [
    (id_, actor, kind, json.loads(payload))
    for id_, actor, kind, payload in cx.execute(
        "SELECT id, actor_id, event_type, payload_json FROM audit_events "
        "WHERE event_type LIKE 'TOOL_CALL_%' ORDER BY id"
    )
]
for id_, actor, kind, p in rows:
    print(f"{id_:>4}  {actor:<22} {kind:<28} {p.get('tool_name')}  {p.get('reason')}")
assert [r[2] for r in rows] == [
    "TOOL_CALL_ALLOWED",            # read, as the service
    "TOOL_CALL_APPROVAL_REQUIRED",  # deletion, asked for by reviewer-1
    "TOOL_CALL_APPROVAL_REQUIRED",  # export, as the service
    "TOOL_CALL_DENIED",             # unknown action, wildcard deny
    "TOOL_CALL_APPROVED",           # approved by reviewer-2
    "TOOL_CALL_ALLOWED",            # identical retry consumes the approval
    "TOOL_CALL_APPROVAL_REQUIRED",  # second retry is held again
], [r[2] for r in rows]
assert all(r[3].get("harness") == "voicegate" for r in rows if r[2] != "TOOL_CALL_APPROVED")
assert rows[1][1] == "human:reviewer-1" and rows[4][1] == "human:reviewer-2"
assert rows[3][3]["reason"] == "MAP_DENIES_TOOL"
print("audit checks passed")
PY

echo "== gate down"
kill "$GATE"; wait "$GATE" 2>/dev/null || true
gate read-transcript service:voicegate-api 2 unreachable
echo "OK"
