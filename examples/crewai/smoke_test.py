"""Keyless smoke test for the CrewAI example.

Runs the real crew (``Crew.kickoff``) with tools from ``MCPServerAdapter``
connected to the real closegate stdio server, and the example's
``before_tool_call`` hook registered. Only the LLM is replaced, by a
scripted ``BaseLLM`` that writes ReAct-format tool calls.

Script: summary (T0, runs) -> confirm_match (T2, blocked by the hook) ->
confirm_match again (T2, approved by the hook, refused by closegate) ->
final answer.

Run::

    uv run --project examples/crewai python examples/crewai/smoke_test.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai.llms.base_llm import BaseLLM  # noqa: E402
from crewai_tools import MCPServerAdapter  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "_shared"))

import agent  # noqa: E402
from closegate_local import find_forced_human_match, prepare_demo_db  # noqa: E402


class ScriptedLLM(BaseLLM):
    """Stands in for the model: one pre-written ReAct step per call."""

    script: list[str]
    prompts: list[Any] = []

    def call(
        self,
        messages,
        tools=None,
        callbacks=None,
        available_functions=None,
        from_task=None,
        from_agent=None,
        response_model=None,
    ):
        self.prompts.append(messages)
        return self.script.pop(0)


def react(tool: str, args: dict) -> str:
    return f"Thought: I should call {tool}.\nAction: {tool}\nAction Input: {json.dumps(args)}"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="closegate-smoke-crewai-") as tmp:
        db_path = prepare_demo_db(Path(tmp) / "recon.db")
        forced = find_forced_human_match(db_path)
        confirm_args = {"match_id": forced["id"], "rationale": "amounts agree"}

        decisions: list[str] = []

        def approver(context) -> bool:
            # Deny the first gated call, approve the second.
            decisions.append(context.tool_name)
            return len(decisions) > 1

        agent.APPROVER = approver

        with MCPServerAdapter(
            agent.server_params(db_path), *agent.EXPOSED_TOOLS, connect_timeout=60
        ) as tools:
            names = {t.name for t in tools}
            assert names == set(agent.EXPOSED_TOOLS), names ^ set(agent.EXPOSED_TOOLS)
            print(f"[ok] MCPServerAdapter loaded {len(names)} filtered closegate tools")

            llm = ScriptedLLM(
                model="scripted",
                script=[
                    react("generate_close_summary", {}),
                    react("confirm_match", confirm_args),
                    react("confirm_match", confirm_args),
                    "Thought: I now know the final answer\n"
                    "Final Answer: closegate refused; escalating to human:controller.",
                ],
            )
            result = agent.build_crew(tools, llm=llm).kickoff()

        assert decisions == ["confirm_match", "confirm_match"], decisions
        print("[ok] before_tool_call hook gated confirm_match (blocked once, approved once)")
        assert "escalating" in result.raw

        # The tool observations are fed back to the model in its next prompt.
        transcript = json.dumps(llm.prompts[-1])
        assert "Close-ready summary" in transcript, "summary observation missing"
        print("[ok] generate_close_summary observation reached the agent")
        assert "ACCOUNT_FORCED_HUMAN" in transcript, "closegate envelope missing"
        assert "always require human review" in transcript
        print(
            f"[ok] approved confirm_match refused by closegate as {agent.ACTOR_ID}: "
            "ACCOUNT_FORCED_HUMAN (verbatim rule_text in observation)"
        )
    print("PASS crewai")
    return 0


if __name__ == "__main__":
    sys.exit(main())
