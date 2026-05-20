"""Agent-side runtime settings (env-driven)."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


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


def load_agent_settings() -> AgentSettings:
    return AgentSettings()


class AnthropicSettings(BaseSettings):
    """Loaded separately so it can be checked in `doctor`."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    anthropic_api_key: str = ""
