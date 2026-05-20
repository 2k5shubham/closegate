"""Shared pytest fixtures for the recon engine tests.

Provides a fresh in-memory recon DB per test, the parsed MatchingSpec, and a
configured ReconciliationService — so tests run isolated and fast without
touching data/recon.db.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from closegate_engine.config import EngineSettings, MatchingSpec, load_matching_spec
from closegate_engine.engine.service import ReconciliationService
from closegate_engine.store import db as dbmod
from closegate_engine.store.seed import load_entries_into_db


REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = REPO_ROOT / "seed"


@pytest.fixture
def settings(tmp_path: Path) -> EngineSettings:
    """Engine settings with an isolated DB per test."""
    return EngineSettings(
        db_path=tmp_path / "recon.db",
        seed_dir=SEED_DIR,
        demo_human_actor="human:test",
        fixed_fx_eur_usd=1.10,
    )


@pytest.fixture
def spec() -> MatchingSpec:
    return load_matching_spec(SEED_DIR / "matching_spec.json")


@pytest.fixture
def seeded_db(settings: EngineSettings) -> EngineSettings:
    """Engine settings pointing at a freshly-seeded DB."""
    cx = dbmod.connect(settings.db_path)
    dbmod.apply_schema(cx)
    load_entries_into_db(cx, settings)
    cx.close()
    return settings


@pytest.fixture
def service(seeded_db: EngineSettings, spec: MatchingSpec) -> ReconciliationService:
    return ReconciliationService(seeded_db, spec)
