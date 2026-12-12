"""Keyless smoke test for the OpenAI Agents SDK example.

Runs the *real* agent loop (``Runner.run``) against the real closegate
stdio server, with the LLM replaced by a scripted ``Model`` that emits a
fixed sequence of tool calls. That exercises everything except the model:
``MCPServerStdio`` start-up, tool listing + filtering, MCP-tool-to-
FunctionTool conversion, ``require_approval`` interruptions, resuming from
``RunState``, and the closegate policy envelope coming back as tool output.

Run::

    uv run --project examples/openai-agents python examples/openai-agents/smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from agents import Runner, set_tracing_disabled
from agents.items import ModelResponse
from agents.models.interface import Model
from agents.usage import Usage
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "_shared"))

import agent  # noqa: E402
from closegate_local import find_forced_human_match, prepare_demo_db  # noqa: E402


class ScriptedModel(Model):
    """Stands in for the LLM: returns pre-written tool calls, one turn at a time."""

    def __init__(self, turns: list[list[Any]]):
        self.turns = turns
        self.seen_inputs: list[Any] = []

    async def get_response(self, system_instructions, input, model_settings, tools, *a, **kw):
        self.seen_inputs.append(input)
        self.tool_names = {t.name for t in tools}
        return ModelResponse(output=self.turns.pop(0), usage=Usage(), response_id=None)

    async def stream_response(self, *a, **kw) -> AsyncIterator[Any]:  # pragma: no cover
        raise NotImplementedError
        yield


def call(call_id: str, name: str, args: dict) -> ResponseFunctionToolCall:
    return ResponseFunctionToolCall(
        type="function_call",
        id=f"fc_{call_id}",
        call_id=call_id,
        name=name,
        arguments=json.dumps(args),
        status="completed",
    )


def say(text: str) -> ResponseOutputMessage:
    return ResponseOutputMessage(
        id="msg_final",
        type="message",
        role="assistant",
        status="completed",
        content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
    )


def tool_outputs(items: Any) -> dict[str, dict]:
    """Map call_id -> parsed closegate JSON from the Responses-format input list.

    The SDK forwards MCP text content as ``[{"type": "input_text", "text": ...}]``.
    """
    out = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("type") == "function_call_output":
            raw = item["output"]
            text = raw if isinstance(raw, str) else "".join(p["text"] for p in raw)
            out[item["call_id"]] = json.loads(text)
    return out


async def main() -> int:
    set_tracing_disabled(True)
    with tempfile.TemporaryDirectory(prefix="closegate-smoke-openai-") as tmp:
        db_path = prepare_demo_db(Path(tmp) / "recon.db")
        forced = find_forced_human_match(db_path)

        model = ScriptedModel(
            [
                [call("c1", "generate_close_summary", {})],
                [
                    call(
                        "c2",
                        "confirm_match",
                        {"match_id": forced["id"], "rationale": "amounts agree"},
                    )
                ],
                [say("closegate refused; escalating to human:controller.")],
            ]
        )

        async with agent.build_server(db_path) as server:
            listed = {t.name for t in await server.list_tools()}
            assert listed == set(agent.EXPOSED_TOOLS), listed ^ set(agent.EXPOSED_TOOLS)
            print(f"[ok] MCPServerStdio listed {len(listed)} filtered closegate tools")

            cg_agent = agent.build_agent(server)
            cg_agent.model = model

            result = await Runner.run(cg_agent, agent.TASK, max_turns=6)
            assert set(agent.EXPOSED_TOOLS) <= model.tool_names, model.tool_names
            print(f"[ok] agent saw tools: {sorted(model.tool_names)}")

            # confirm_match is T2 -> the run pauses for approval.
            assert [i.name for i in result.interruptions] == ["confirm_match"], result.interruptions
            print("[ok] run paused: confirm_match requires approval (require_approval)")

            # Simulate the operator approving it client-side. The server gate
            # still decides, under the agent's llm: identity.
            state = result.to_state()
            state.approve(result.interruptions[0])
            result = await Runner.run(cg_agent, state, max_turns=6)
            assert not result.interruptions
            assert result.final_output.startswith("closegate refused")

        outputs = tool_outputs(model.seen_inputs[-1])
        summary = outputs["c1"]
        print(f"[ok] generate_close_summary: {summary['narrative']}")

        envelope = outputs["c2"]
        assert envelope["requires_human_approval"] is True, envelope
        pv = envelope["policy_violation"]
        assert pv["reason"] == "ACCOUNT_FORCED_HUMAN", pv
        print(f"[ok] approved call still refused by closegate as {agent.ACTOR_ID}: {pv['reason']}")
        print(f"     rule_text: {pv['rule_text']}")
        print(f"     rule_source: {pv['rule_source']}")
    print("PASS openai-agents")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
