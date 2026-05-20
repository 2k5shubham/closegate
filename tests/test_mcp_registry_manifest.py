"""Drift guard for the MCP-registry manifest.

`mcp/server.json` lists the tools and tier annotations that we publish
to the public MCP registries. Those values must stay in sync with the
actual ``@app.tool()`` decorations on the FastMCP app, otherwise the
registry advertises tools or tiers that don't exist at runtime.

This test catches drift the moment a developer adds, renames, or
re-tiers a tool without updating the manifest.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from closegate_engine.config import EngineSettings, MatchingSpec
from closegate_engine.mcp_server.server import build_app


REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "mcp" / "server.json"


@pytest.fixture
def manifest() -> dict:
    return json.loads(MANIFEST.read_text())


@pytest.fixture
def runtime_tool_names(seeded_db: EngineSettings, spec: MatchingSpec) -> set[str]:
    """The actual set of tool names the FastMCP app exposes."""
    import asyncio

    async def _list():
        app, _service = build_app(settings=seeded_db, spec=spec)
        return {t.name for t in await app.list_tools()}

    return asyncio.run(_list())


# ---------------------------------------------------------------------------
# Manifest shape
# ---------------------------------------------------------------------------


def test_manifest_is_valid_json(manifest):
    assert manifest["name"]
    assert manifest["version"]
    assert manifest["description"]
    assert manifest["repository"]["url"]
    assert manifest["packages"]


def test_manifest_lists_pypi_and_docker_packages(manifest):
    registries = {p["registryName"] for p in manifest["packages"]}
    assert {"pypi", "docker"} <= registries


def test_pypi_package_pins_python_version(manifest):
    pypi = next(p for p in manifest["packages"] if p["registryName"] == "pypi")
    assert pypi["name"] == "closegate-engine"
    assert pypi.get("runtimeHint", "").startswith("python>=3.")


# ---------------------------------------------------------------------------
# Tool list sync (the drift-catcher)
# ---------------------------------------------------------------------------


def test_manifest_tool_names_match_runtime(manifest, runtime_tool_names):
    """Every tool advertised in server.json must exist on the live MCP app."""
    advertised = {t["name"] for t in manifest["tools"]}
    runtime_only = runtime_tool_names - advertised
    manifest_only = advertised - runtime_tool_names
    assert not runtime_only, (
        f"Tools live on the MCP app but missing from mcp/server.json: "
        f"{sorted(runtime_only)}. Add them to the manifest before "
        f"submitting to the registry."
    )
    assert not manifest_only, (
        f"Tools listed in mcp/server.json that don't exist on the MCP "
        f"app: {sorted(manifest_only)}. Either add the tool or drop it "
        f"from the manifest."
    )


def test_every_manifest_tool_has_a_tier(manifest):
    valid_tiers = {"T0", "T1", "T2", "T3"}
    for tool in manifest["tools"]:
        assert tool["tier"] in valid_tiers, (
            f"Tool {tool['name']} has invalid tier {tool['tier']!r}; "
            f"valid: {valid_tiers}"
        )


def test_irreversible_ap_submission_is_t3(manifest):
    """Regression guard: the canonical irreversible action must stay T3."""
    submit = next(t for t in manifest["tools"] if t["name"] == "ap_submit_payment_run")
    assert submit["tier"] == "T3"


# ---------------------------------------------------------------------------
# Smithery YAML co-existence
# ---------------------------------------------------------------------------


def test_smithery_yaml_exists():
    smithery = REPO_ROOT / "mcp" / "smithery.yaml"
    assert smithery.is_file()
    text = smithery.read_text()
    assert "closegate-engine" in text
    assert "CLOSEGATE_ACTOR_ID" in text or "closegateActorId" in text
