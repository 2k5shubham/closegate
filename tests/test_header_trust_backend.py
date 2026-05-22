"""closegate_agent.auth_backend.HeaderTrustBackend — env override tests.

Covers the `CLOSEGATE_HEADER_TRUST_HEADER` and `CLOSEGATE_HEADER_TRUST_PREFIX`
env vars that adopters set when fronting closegate with Cloudflare Access,
oauth2-proxy, or any reverse proxy that uses a non-default header convention.
"""

from __future__ import annotations

import pytest

from closegate_agent.auth_backend import (
    AuthError,
    HeaderTrustBackend,
    get_auth_backend,
)


# --- Defaults ---------------------------------------------------------------


def test_default_header_is_x_actor_id(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_HEADER_TRUST_HEADER", raising=False)
    monkeypatch.delenv("CLOSEGATE_HEADER_TRUST_PREFIX", raising=False)
    backend = HeaderTrustBackend()
    assert backend.header == "x-actor-id"


def test_default_auto_prefix_is_human_proxy(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_HEADER_TRUST_PREFIX", raising=False)
    backend = HeaderTrustBackend()
    assert backend.auto_prefix == "human:proxy"


# --- Env override ----------------------------------------------------------


def test_env_overrides_header_name(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_HEADER", "cf-access-authenticated-user-email")
    backend = HeaderTrustBackend()
    assert backend.header == "cf-access-authenticated-user-email"


def test_env_overrides_auto_prefix(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_PREFIX", "human:saml")
    backend = HeaderTrustBackend()
    assert backend.auto_prefix == "human:saml"


def test_get_auth_backend_picks_up_env_each_call(monkeypatch):
    """The factory constructs fresh — late-binding for docker-compose."""
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_HEADER", "cf-access-authenticated-user-email")
    b1 = get_auth_backend()
    assert b1.header == "cf-access-authenticated-user-email"

    # Change env, get a fresh backend, confirm it picks up the new value.
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_HEADER", "x-auth-request-email")
    b2 = get_auth_backend()
    assert b2.header == "x-auth-request-email"


# --- Explicit args override env --------------------------------------------


def test_explicit_header_arg_beats_env(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_HEADER", "via-env")
    backend = HeaderTrustBackend(header="via-arg")
    assert backend.header == "via-arg"


def test_explicit_auto_prefix_arg_beats_env(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_HEADER_TRUST_PREFIX", "human:env")
    backend = HeaderTrustBackend(auto_prefix="human:arg")
    assert backend.auto_prefix == "human:arg"


# --- Resolve behaviour ------------------------------------------------------


def test_prefixed_actor_id_passes_through(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_HEADER_TRUST_HEADER", raising=False)
    backend = HeaderTrustBackend()
    result = backend.resolve({"X-Actor-Id": "human:alice"})
    assert result.actor_id == "human:alice"
    assert result.display_name == "human:alice"


def test_bare_value_gets_auto_prefixed():
    # Default prefix `human:proxy` for a Cloudflare Access-style email header.
    backend = HeaderTrustBackend(
        header="cf-access-authenticated-user-email",
        auto_prefix="human:cfaccess",
    )
    result = backend.resolve({"Cf-Access-Authenticated-User-Email": "alice@example.com"})
    assert result.actor_id == "human:cfaccess:alice@example.com"
    assert result.display_name == "alice@example.com"


def test_empty_auto_prefix_refuses_bare_value():
    backend = HeaderTrustBackend(header="x-auth-email", auto_prefix="")
    with pytest.raises(AuthError, match="no recognised prefix"):
        backend.resolve({"X-Auth-Email": "alice@example.com"})


def test_missing_header_refuses():
    backend = HeaderTrustBackend()
    with pytest.raises(AuthError, match="missing required"):
        backend.resolve({})


def test_known_engine_prefix_passes(monkeypatch):
    backend = HeaderTrustBackend()
    result = backend.resolve({"X-Actor-Id": "engine:nightly-cron"})
    assert result.actor_id == "engine:nightly-cron"


def test_known_llm_prefix_passes(monkeypatch):
    backend = HeaderTrustBackend()
    result = backend.resolve({"X-Actor-Id": "llm:claude-sonnet-4-6"})
    assert result.actor_id == "llm:claude-sonnet-4-6"


# --- Header-name case-insensitivity ----------------------------------------


def test_header_lookup_is_case_insensitive(monkeypatch):
    backend = HeaderTrustBackend(header="X-Custom-Actor")
    # FastAPI normalises headers; we lowercase on store + lookup.
    result = backend.resolve({"x-custom-actor": "human:alice"})
    assert result.actor_id == "human:alice"
