"""Skill loader: substitutes verbatim spec text into recon_operator.md.

The skill file is the canonical operator-role definition. It contains
placeholders of the form `{INJECTED_AT_LOAD: spec.X}` which we replace at
startup with the verbatim contents of the parsed MatchingSpec. If a placeholder
fails to resolve, startup fails — we never ship a system prompt with stale or
missing rule text.
"""

from __future__ import annotations

import re
from pathlib import Path

from closegate_engine.config import MatchingSpec


SKILL_FILE = Path(__file__).resolve().parent.parent / "skills" / "recon_operator.md"

_PLACEHOLDER_RE = re.compile(r"\{INJECTED_AT_LOAD:\s*spec\.(\w+)\}")


def _resolve(value_name: str, spec: MatchingSpec) -> str:
    """Render a single placeholder. Lists become bullet points; strings pass through."""
    if not hasattr(spec, value_name):
        raise ValueError(
            f"recon_operator.md references {{INJECTED_AT_LOAD: spec.{value_name}}} "
            f"but MatchingSpec has no field named {value_name!r}. Update the skill "
            f"text or add the field."
        )
    value = getattr(spec, value_name)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        # Render as a numbered list with the JSON-pointer source.
        if all(isinstance(v, str) for v in value):
            return "\n".join(
                f"{i}. {text}\n   _source: matching_spec.json#/{value_name}/{i}_"
                for i, text in enumerate(value)
            )
    raise ValueError(
        f"Cannot render spec.{value_name} of type {type(value).__name__} into the skill prompt."
    )


def render_system_prompt(spec: MatchingSpec, skill_file: Path | None = None) -> str:
    """Read the skill file and substitute placeholders. Returns the final prompt.

    Raises ValueError if any placeholder fails to resolve.
    """
    path = skill_file or SKILL_FILE
    text = path.read_text()
    unresolved: list[str] = []

    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        try:
            return _resolve(name, spec)
        except ValueError as exc:
            unresolved.append(str(exc))
            return match.group(0)

    rendered = _PLACEHOLDER_RE.sub(repl, text)
    if unresolved:
        raise ValueError(
            "Failed to render system prompt; unresolved placeholders:\n  "
            + "\n  ".join(unresolved)
        )
    # Sanity: no leftover placeholders.
    leftover = _PLACEHOLDER_RE.findall(rendered)
    if leftover:
        raise ValueError(
            f"recon_operator.md still contains unresolved placeholders: {leftover!r}"
        )
    return rendered
