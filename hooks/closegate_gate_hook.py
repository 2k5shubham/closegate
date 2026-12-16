#!/usr/bin/env python3
"""closegate PreToolUse hook for Claude Code and Codex: ask the gate before a tool runs.

The harness pipes the proposed tool call to this script as JSON on stdin. If the
tool name matches the configured pattern, the script sends the call to
closegate's tool-call gate (``POST <gate>/gate/tool-call``) and:

* exits 0 with no output when the gate allows the call (the harness's normal
  permission flow still applies);
* exits 2 with the gate's reason on stderr when the gate denies it;
* exits 2 with the request id and how a human signs off when the gate needs
  an approval;
* exits 2 when the gate cannot be reached or answers with anything it does not
  understand, and when its own configuration is missing or invalid. It fails
  closed.

Tools that do not match the pattern pass untouched (exit 0). The pattern is
empty by default, so the hook does nothing until you opt in.

Configuration, from the environment (the first one set wins):

    pattern   CLOSEGATE_HOOK_TOOLS     | CLAUDE_PLUGIN_OPTION_GATED_TOOLS   (regex, re.search)
    actor     CLOSEGATE_HOOK_ACTOR_ID  | CLAUDE_PLUGIN_OPTION_ACTOR_ID      (must be llm:...)
    gate URL  CLOSEGATE_GATE_URL       | CLAUDE_PLUGIN_OPTION_GATE_URL      (default http://127.0.0.1:8001)
    token     CLOSEGATE_GATE_TOKEN     | CLAUDE_PLUGIN_OPTION_GATE_TOKEN    (bearer token, optional)
    timeout   CLOSEGATE_GATE_TIMEOUT   (seconds, default 10)
    log       CLOSEGATE_HOOK_LOG       (JSON Lines file for decisions the hook makes itself)

The actor comes only from this configuration, never from the tool call, so the
agent cannot pick who it acts as. Decisions the gate makes are rows in its
append-only audit log; decisions the hook makes on its own (gate unreachable,
bad configuration) can only be written to the local log file above.

Standard library only, so it runs under any ``python3`` without installing closegate.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_GATE_URL = "http://127.0.0.1:8001"
ALLOW, BLOCK = 0, 2


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return default


def _log_path() -> Path:
    explicit = _env("CLOSEGATE_HOOK_LOG")
    if explicit:
        return Path(explicit).expanduser()
    data = _env("CLAUDE_PLUGIN_DATA", "PLUGIN_DATA")
    if data:
        return Path(data) / "closegate-hook-decisions.jsonl"
    return Path.home() / ".closegate" / "hook-decisions.jsonl"


def _local_log(record: dict[str, Any]) -> None:
    """Best effort: a failure to log never turns a block into an allow."""
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # timezone.utc, not datetime.UTC: this script must run on any python3.
        record = {"ts": datetime.now(timezone.utc).isoformat(), **record}  # noqa: UP017
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
    except Exception:  # noqa: BLE001 - logging is best effort by design
        pass


def _block(message: str, *, tool_name: str | None, local: bool, **extra: Any) -> int:
    if local:
        _local_log({"decision": "deny", "tool_name": tool_name, "reason": message, **extra})
    print(message, file=sys.stderr)
    return BLOCK


def ask_gate(
    url: str, token: str, actor: str, body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    """POST the call to the gate. Raises on any transport or protocol problem."""
    req = urllib.request.Request(
        url.rstrip("/") + "/gate/tool-call",
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "X-Actor-Id": actor},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - configured URL
        answer = json.loads(resp.read().decode())
    if not isinstance(answer, dict):
        raise ValueError("the gate's answer is not a JSON object")
    return answer


def _cite(answer: dict[str, Any]) -> str:
    text = answer.get("rule_text") or ""
    source = answer.get("rule_source") or ""
    detail = answer.get("detail") or ""
    out = f'({answer.get("reason")}): "{text}" [{source}]'
    if detail:
        out += f" {detail}"
    return out


def run(payload: dict[str, Any]) -> int:
    if payload.get("hook_event_name", "PreToolUse") != "PreToolUse":
        return ALLOW
    tool_name = payload.get("tool_name")
    pattern = _env("CLOSEGATE_HOOK_TOOLS", "CLAUDE_PLUGIN_OPTION_GATED_TOOLS")
    if not pattern:
        return ALLOW  # opt-in: nothing is gated until a pattern is configured
    try:
        gated = re.compile(pattern)
    except re.error as exc:
        return _block(
            f"closegate hook: the gated-tools pattern {pattern!r} is not a valid regex ({exc}); "
            "blocking every matched call until it is fixed.",
            tool_name=tool_name,
            local=True,
        )
    if not isinstance(tool_name, str):
        return _block(
            "closegate hook: the hook input has no tool_name; blocking.",
            tool_name=None,
            local=True,
        )
    if not gated.search(tool_name):
        return ALLOW

    actor = _env("CLOSEGATE_HOOK_ACTOR_ID", "CLAUDE_PLUGIN_OPTION_ACTOR_ID")
    if not actor.startswith("llm:"):
        return _block(
            f"closegate hook: {tool_name} is gated but no llm: actor id is configured "
            f"(got {actor!r}). Set the plugin's actor_id option or CLOSEGATE_HOOK_ACTOR_ID "
            "to the agent's own id, for example llm:claude-code. Blocked.",
            tool_name=tool_name,
            local=True,
        )
    url = _env("CLOSEGATE_GATE_URL", "CLAUDE_PLUGIN_OPTION_GATE_URL", default=DEFAULT_GATE_URL)
    token = _env("CLOSEGATE_GATE_TOKEN", "CLAUDE_PLUGIN_OPTION_GATE_TOKEN")
    try:
        timeout = float(_env("CLOSEGATE_GATE_TIMEOUT", default="10"))
    except ValueError:
        timeout = 10.0
    tool_input = payload.get("tool_input")
    body = {
        "tool_name": tool_name,
        "tool_input": tool_input if isinstance(tool_input, dict) else {},
        "session_id": payload.get("session_id"),
        "tool_use_id": payload.get("tool_use_id"),
        "harness": _env("CLOSEGATE_HOOK_HARNESS")
        or ("codex" if "turn_id" in payload else "claude-code"),
    }
    try:
        answer = ask_gate(url, token, actor, body, timeout)
    except urllib.error.HTTPError as exc:
        return _block(
            f"closegate hook: the gate at {url} refused the request (HTTP {exc.code}); "
            f"{tool_name} is blocked. Check the gate's token and logs.",
            tool_name=tool_name,
            local=True,
            actor=actor,
        )
    except Exception as exc:  # noqa: BLE001 - any failure to get an answer blocks
        return _block(
            f"closegate hook: the gate at {url} is unreachable or answered badly ({exc}); "
            f"{tool_name} is blocked (fail closed). Start it with "
            "`closegate-engine mcp serve --transport http`, then retry.",
            tool_name=tool_name,
            local=True,
            actor=actor,
        )

    decision = answer.get("decision")
    audit = f"audit row {answer.get('audit_id')}"
    if decision == "allow":
        return ALLOW
    if decision == "requires_human_approval":
        rid = answer.get("request_id")
        return _block(
            f"closegate requires human approval for {tool_name} {_cite(answer)} "
            f"Request {rid}, {audit}. Stop and tell the user. A human other than you approves "
            f"it on the gate host with: CLOSEGATE_ACTOR_ID=human:<their id> closegate-engine "
            f'toolgate approve {rid} --rationale "<why>". After that, retry the identical call '
            "once. Do not run the approval yourself or change the arguments to get under a rule.",
            tool_name=tool_name,
            local=False,
        )
    if decision == "deny":
        return _block(
            f"closegate denied {tool_name} {_cite(answer)} ({audit}). This is the policy's "
            "answer, not a transient error: do not retry it under a different framing; tell the "
            "user which rule blocked it.",
            tool_name=tool_name,
            local=False,
        )
    return _block(
        f"closegate hook: the gate answered with an unknown decision {decision!r}; "
        f"{tool_name} is blocked.",
        tool_name=tool_name,
        local=True,
        actor=actor,
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("hook input is not a JSON object")
    except Exception as exc:  # noqa: BLE001
        return _block(
            f"closegate hook: cannot read the hook input ({exc}); blocking.",
            tool_name=None,
            local=True,
        )
    try:
        return run(payload)
    except Exception as exc:  # noqa: BLE001 - never fail open on a bug
        return _block(
            f"closegate hook: internal error ({exc!r}); blocking.",
            tool_name=payload.get("tool_name"),
            local=True,
        )


if __name__ == "__main__":
    sys.exit(main())
