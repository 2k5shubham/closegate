"""Keyless smoke test for the LangGraph template.

Runs the template's real graph (``create_agent`` + ``HumanInTheLoopMiddleware``
+ ``InMemorySaver``) against the real closegate stdio server loaded through
``langchain-mcp-adapters``. Only the chat model is replaced, by a scripted
fake that emits fixed tool calls, so no API key is needed.

Run::

    uv run --project templates/langgraph-recon python templates/langgraph-recon/smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import main  # noqa: E402
from closegate_local import CORE_TOOLS, find_forced_human_match, prepare_demo_db  # noqa: E402


class ScriptedChatModel(GenericFakeChatModel):
    """GenericFakeChatModel that accepts bind_tools (the tools are ignored)."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_json(msg: ToolMessage) -> dict:
    content = msg.content
    if isinstance(content, list):  # list of content blocks
        content = "".join(b["text"] for b in content if b.get("type") == "text")
    return json.loads(content)


async def main_async() -> int:
    with tempfile.TemporaryDirectory(prefix="closegate-smoke-langgraph-") as tmp:
        db_path = prepare_demo_db(Path(tmp) / "recon.db")
        forced = find_forced_human_match(db_path)

        tools = await main.mcp_client(db_path).get_tools()
        names = {t.name for t in tools}
        assert CORE_TOOLS <= names, CORE_TOOLS - names
        print(f"[ok] langchain-mcp-adapters loaded {len(tools)} closegate tools")

        model = ScriptedChatModel(
            messages=iter(
                [
                    AIMessage(
                        "", tool_calls=[{"id": "c1", "name": "generate_close_summary", "args": {}}]
                    ),
                    AIMessage(
                        "",
                        tool_calls=[
                            {
                                "id": "c2",
                                "name": "confirm_match",
                                "args": {"match_id": forced["id"], "rationale": "amounts agree"},
                            }
                        ],
                    ),
                    AIMessage("closegate refused the confirm; escalating to human:controller."),
                ]
            )
        )
        agent = main.build_agent(model, tools)

        reviewed: list[str] = []

        def approve(request: dict) -> dict:
            # The human approves client-side; closegate's gate still decides.
            reviewed.append(request["name"])
            return {"type": "approve"}

        result = await main.run(agent, main.TASK, decide=approve)
        assert reviewed == ["confirm_match"], reviewed
        print("[ok] HumanInTheLoopMiddleware paused before confirm_match (T2) only")

        outputs = {
            m.tool_call_id: tool_json(m) for m in result["messages"] if isinstance(m, ToolMessage)
        }
        print(f"[ok] generate_close_summary: {outputs['c1']['narrative']}")

        envelope = outputs["c2"]
        assert envelope.get("requires_human_approval") is True, envelope
        pv = envelope["policy_violation"]
        assert pv["reason"] == "ACCOUNT_FORCED_HUMAN", pv
        print(f"[ok] approved call still refused by closegate as {main.ACTOR_ID}: {pv['reason']}")
        print(f"     rule_text: {pv['rule_text']}")
        print(f"     rule_source: {pv['rule_source']}")
    print("PASS langgraph-recon")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
