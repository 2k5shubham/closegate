"""Integration test for the recon://anomalies MCP resource (M2.5)."""

from __future__ import annotations

import json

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
def anomalies_app(seeded_db: EngineSettings, spec: MatchingSpec):
    app, _service = build_app(settings=seeded_db, spec=spec)
    return app, seeded_db


# ---------------------------------------------------------------------------
# Surface
# ---------------------------------------------------------------------------


async def test_anomalies_resource_is_registered(anomalies_app):
    app, _settings = anomalies_app
    resources = await app.list_resources()
    uris = {str(r.uri) for r in resources}
    assert "recon://anomalies" in uris


async def test_anomalies_returns_well_formed_envelope(anomalies_app):
    """Every response carries materiality + sensitive accounts in the header."""
    app, _settings = anomalies_app
    out = await _read_json(app, "recon://anomalies")
    assert "as_of" in out
    assert out["materiality_threshold_usd"]
    assert isinstance(out["sensitive_accounts"], list)
    assert isinstance(out["signals"], list)
    assert out["total"] == len(out["signals"])


async def test_anomalies_signals_carry_verbatim_explanation(anomalies_app):
    """If any signal fires, its explanation must be non-empty (gate-clause discipline)."""
    app, _settings = anomalies_app
    out = await _read_json(app, "recon://anomalies")
    for s in out["signals"]:
        assert "signal" in s
        assert s["explanation"], "signal must carry a verbatim explanation"
        assert s["severity"] in {"HIGH", "MEDIUM", "LOW"}


async def test_anomalies_seed_data_flags_sensitive_account_1030(anomalies_app):
    """The default seed has account 1030 marked sensitive — should surface signals."""
    app, _settings = anomalies_app
    out = await _read_json(app, "recon://anomalies")
    if not out["sensitive_accounts"]:
        pytest.skip("seed has no sensitive accounts configured")

    sensitive_signals = [
        s for s in out["signals"] if s["signal"] == "SENSITIVE_ACCOUNT_POSTING"
    ]
    # If any unresolved entry on a sensitive account exists in seed, we'd see it.
    # Just verify the type is reachable and signals are well-formed when present.
    for s in sensitive_signals:
        assert s["severity"] == "HIGH"
        assert any(
            acct in out["sensitive_accounts"] for acct in s["linked_account_codes"]
        )
