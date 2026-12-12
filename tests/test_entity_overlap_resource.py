"""Integration test for the recon://entity-overlap MCP resource (M2.4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from closegate_engine.config import EngineSettings, MatchingSpec
from closegate_engine.mcp_server.server import build_app


async def _read_json(app, uri: str) -> dict:
    contents = await app.read_resource(uri)
    if isinstance(contents, list):
        text = "\n".join(c.content for c in contents)
    else:
        text = getattr(contents, "content", str(contents))
    return json.loads(text)


@pytest.fixture
def overlap_app(seeded_db: EngineSettings, spec: MatchingSpec):
    """Build app pointing at seeded_db whose seed_dir has no entities.json."""
    app, _service = build_app(settings=seeded_db, spec=spec)
    return app, seeded_db


@pytest.fixture
def holdco_app(seeded_db: EngineSettings, spec: MatchingSpec, tmp_path: Path):
    """Build app whose seed_dir has the seeds/holdco-shaped 3-entity file."""
    entities = [
        {
            "entity_id": "us-parent",
            "name": "US Parent",
            "timezone": "America/New_York",
            "cutoff_time": "23:59",
        },
        {
            "entity_id": "uk-sub",
            "name": "UK Sub",
            "timezone": "Europe/London",
            "cutoff_time": "23:59",
        },
        {
            "entity_id": "de-sub",
            "name": "DE Sub",
            "timezone": "Europe/Berlin",
            "cutoff_time": "23:59",
        },
    ]
    # Override seed_dir on the settings to a fresh dir we control.
    new_seed = tmp_path / "seed"
    new_seed.mkdir()
    (new_seed / "entities.json").write_text(json.dumps(entities))
    seeded_db.seed_dir = new_seed
    app, _service = build_app(settings=seeded_db, spec=spec)
    return app, seeded_db


# ---------------------------------------------------------------------------
# Surface
# ---------------------------------------------------------------------------


async def test_resource_is_registered(overlap_app):
    app, _settings = overlap_app
    resources = await app.list_resources()
    uris = {str(r.uri) for r in resources}
    assert "recon://entity-overlap" in uris


# ---------------------------------------------------------------------------
# No entities.json → no overlap (the demo default)
# ---------------------------------------------------------------------------


async def test_no_entities_file_returns_no_overlap(overlap_app):
    """The default seed/ has no entities.json — analyzer says no overlap, no error."""
    app, _settings = overlap_app
    out = await _read_json(app, "recon://entity-overlap")
    assert out["has_overlap"] is False
    assert out["entity_closes"] == []
    assert out["overlap_windows"] == []


# ---------------------------------------------------------------------------
# Holdco scenario (3 entities, 3 timezones)
# ---------------------------------------------------------------------------


async def test_holdco_scenario_surfaces_overlap_windows(holdco_app):
    app, _settings = holdco_app
    out = await _read_json(app, "recon://entity-overlap")
    assert out["has_overlap"] is True
    assert len(out["entity_closes"]) == 3
    assert len(out["overlap_windows"]) == 2
    # At least one window should straddle UTC midnight (US ↔ Europe gap).
    assert any(w["straddles_utc_midnight"] for w in out["overlap_windows"])


async def test_holdco_close_instants_sorted(holdco_app):
    app, _settings = holdco_app
    out = await _read_json(app, "recon://entity-overlap")
    closes = out["entity_closes"]
    timestamps = [c["close_at_utc"] for c in closes]
    assert timestamps == sorted(timestamps), (
        "entity_closes must be sorted by close_at_utc ascending"
    )
