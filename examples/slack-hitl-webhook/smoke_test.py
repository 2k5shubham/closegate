"""Smoke test for the Slack HITL webhook example (no Slack, no API key).

Starts a local HTTP receiver standing in for a Slack Incoming Webhook,
points ``SLACK_WEBHOOK_URL`` at it, runs ``demo.run_demo`` against the
real closegate MCP server, and checks:

* the agent's confirm was refused with the verbatim always-human rule;
* exactly one Block Kit message reached the webhook, naming the match,
  the escalation target, and a deeplink back to closegate;
* the agent could not resolve the escalation; the controller could, and
  the controller's confirm moved the match to CONFIRMED;
* the audit trail records each step under the right actor.

Run from the repo root::

    uv run python examples/slack-hitl-webhook/smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "_shared"))

import demo  # noqa: E402
from closegate_local import prepare_demo_db  # noqa: E402

received: list[dict] = []


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"]))
        received.append(json.loads(body))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")  # what Slack's webhook endpoint answers

    def log_message(self, *args):
        pass


def main() -> int:
    server = HTTPServer(("127.0.0.1", 0), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ["SLACK_WEBHOOK_URL"] = f"http://127.0.0.1:{server.server_port}/services/T/B/X"
    try:
        with tempfile.TemporaryDirectory(prefix="closegate-smoke-hitl-") as tmp:
            db_path = prepare_demo_db(Path(tmp) / "recon.db")
            r = asyncio.run(demo.run_demo(db_path))
    finally:
        server.shutdown()

    assert r.agent_refusal.get("requires_human_approval") is True, r.agent_refusal
    assert r.agent_refusal["policy_violation"]["reason"] == "ACCOUNT_FORCED_HUMAN"
    print("[ok] agent confirm refused: ACCOUNT_FORCED_HUMAN (verbatim rule_text returned)")

    assert r.outbox_counts == {"processed": 1, "failed": 0, "dead_letter": 0}, r.outbox_counts
    assert len(received) == 1, received
    msg = received[0]
    rendered = json.dumps(msg["blocks"])
    assert r.match_id in rendered and demo.CONTROLLER in rendered, rendered
    assert f"{demo.WEB_BASE_URL}/matches/{r.match_id}" in rendered, rendered
    print(f"[ok] webhook received 1 Block Kit message: {msg['text']!r}")

    assert "cannot be resolved by llm:recon-agent" in r.agent_resolve_attempt["error"]
    print("[ok] agent could not resolve an escalation addressed to human:controller")

    assert r.controller_confirm.get("state") == "CONFIRMED", r.controller_confirm
    assert r.controller_resolve.get("status") == "RESOLVED_CONFIRM", r.controller_resolve
    print("[ok] human:controller confirmed the match and resolved the escalation")

    trail = [(e["actor_id"], e["event_type"]) for e in r.audit]
    for step in [
        (demo.AGENT, "MATCH_ESCALATED"),
        (demo.CONTROLLER, "MATCH_CONFIRMED"),
        (demo.CONTROLLER, "ESCALATION_RESOLVED"),
    ]:
        assert step in trail, (step, trail)
    print(
        f"[ok] audit trail has {len(trail)} events for the match, incl. escalation, "
        "human confirm, resolution"
    )
    print("PASS slack-hitl-webhook")
    return 0


if __name__ == "__main__":
    sys.exit(main())
