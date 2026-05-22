"""Agent-side runtime settings (env-driven)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


Environment = Literal["dev", "staging", "prod"]


def _default_environment() -> Environment:
    """Read the un-prefixed ``CLOSEGATE_ENV``; fall back to ``dev``.

    The ``environment`` field on :class:`AgentSettings` is auto-prefixed
    with ``CLOSEGATE_AGENT_`` by pydantic-settings, so the field's own env
    name is ``CLOSEGATE_AGENT_ENVIRONMENT``. We additionally honour the
    un-prefixed ``CLOSEGATE_ENV`` so a single env var in docker-compose
    drives all three services at once.
    """
    raw = os.environ.get("CLOSEGATE_ENV", "dev").lower()
    if raw not in {"dev", "staging", "prod"}:
        return "dev"
    return raw  # type: ignore[return-value]


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CLOSEGATE_AGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_path: Path = Path("./data/agent.db")
    port: int = 8000
    model: str = "claude-opus-4-7"
    eval_model: str = "claude-sonnet-4-6"
    # NB: env name remains CLOSEGATE_ENGINE_MCP_URL (no CLOSEGATE_AGENT_ prefix); see Settings()
    # below for the override.
    engine_mcp_url: str = "http://localhost:8001/mcp"

    # Deployment environment — drives the dev-mode banner in the web UI
    # and any future env-aware logging / telemetry. Default reads the
    # un-prefixed CLOSEGATE_ENV so docker-compose can set it once.
    environment: Environment = "dev"

    def __init__(self, **kwargs):
        if "environment" not in kwargs and "CLOSEGATE_AGENT_ENVIRONMENT" not in os.environ:
            kwargs["environment"] = _default_environment()
        super().__init__(**kwargs)


def load_agent_settings() -> AgentSettings:
    return AgentSettings()


class AnthropicSettings(BaseSettings):
    """Loaded separately so it can be checked in `doctor`."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    anthropic_api_key: str = ""
