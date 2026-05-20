"""Skill-sync byte-equivalence: the runtime canonical and Claude Code skill must match.

`make skill-sync` is the source of truth. This test verifies it has been run
recently — if drift exists, fix the canonical first then re-run skill-sync.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CANONICAL = REPO / "packages/closegate_agent/src/closegate_agent/skills/recon_operator.md"
CLAUDE_CODE = REPO / ".claude/skills/recon-operator/SKILL.md"


def test_skill_files_are_byte_identical():
    if not CLAUDE_CODE.exists():
        pytest.skip(
            "Run `make skill-sync` before running this test. "
            "Claude Code skill copy is missing."
        )
    assert CANONICAL.read_bytes() == CLAUDE_CODE.read_bytes(), (
        "Skill files have drifted. Edit the canonical "
        "(packages/agent_service/.../skills/recon_operator.md), then run "
        "`make skill-sync`."
    )
