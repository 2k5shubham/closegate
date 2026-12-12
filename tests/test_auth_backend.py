"""Tests for the v1.0 AuthBackend Protocol (Phase 2)."""

from __future__ import annotations

import pytest
from closegate_agent.auth_backend import (
    AuthBackend,
    AuthError,
    AuthResult,
    HeaderTrustBackend,
    OIDCBackend,
    OIDCBackendNotImplemented,
    get_auth_backend,
    register_auth_backend,
)

# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


def test_header_trust_satisfies_protocol():
    assert isinstance(HeaderTrustBackend(), AuthBackend)


def test_oidc_satisfies_protocol():
    """Scaffold still satisfies the Protocol — resolve raises but exists."""
    backend = OIDCBackend(
        issuer="https://example.com",
        audience="closegate",
        jwks_url="https://example.com/jwks",
    )
    assert isinstance(backend, AuthBackend)


def test_both_backends_report_their_name():
    assert HeaderTrustBackend().name == "header-trust"
    assert OIDCBackend(issuer="i", audience="a").name == "oidc"


# ---------------------------------------------------------------------------
# HeaderTrustBackend behavior
# ---------------------------------------------------------------------------


def test_header_trust_returns_actor_id_when_header_set():
    backend = HeaderTrustBackend()
    out = backend.resolve({"X-Actor-Id": "human:alice"})
    assert isinstance(out, AuthResult)
    assert out.actor_id == "human:alice"
    assert out.display_name == "human:alice"


def test_header_trust_is_header_name_case_insensitive():
    backend = HeaderTrustBackend()
    for header in ("X-Actor-Id", "x-actor-id", "X-ACTOR-ID"):
        assert backend.resolve({header: "human:alice"}).actor_id == "human:alice"


def test_header_trust_raises_when_header_missing():
    backend = HeaderTrustBackend()
    with pytest.raises(AuthError, match="missing required"):
        backend.resolve({})


def test_header_trust_raises_when_header_empty():
    backend = HeaderTrustBackend()
    with pytest.raises(AuthError, match="missing required"):
        backend.resolve({"x-actor-id": ""})


def test_header_trust_rejects_unrecognized_prefix():
    """SoD model relies on the human:/llm:/engine: prefix discipline."""
    backend = HeaderTrustBackend()
    with pytest.raises(AuthError, match="no recognised prefix"):
        backend.resolve({"x-actor-id": "anon:randomuser"})


def test_header_trust_accepts_all_three_prefixes():
    backend = HeaderTrustBackend()
    for actor in ("human:alice", "llm:claude-sonnet", "engine:v1"):
        out = backend.resolve({"x-actor-id": actor})
        assert out.actor_id == actor


def test_header_trust_custom_header_name():
    backend = HeaderTrustBackend(header="X-Closegate-Actor")
    out = backend.resolve({"X-Closegate-Actor": "human:alice"})
    assert out.actor_id == "human:alice"
    # Default header name no longer works:
    with pytest.raises(AuthError):
        backend.resolve({"X-Actor-Id": "human:alice"})


# ---------------------------------------------------------------------------
# OIDCBackend scaffold
# ---------------------------------------------------------------------------


def test_oidc_resolve_raises_with_scaffold_pointer():
    backend = OIDCBackend(
        issuer="https://your-tenant.okta.com",
        audience="closegate-prod",
        jwks_url="https://your-tenant.okta.com/oauth2/.well-known/jwks.json",
    )
    with pytest.raises(OIDCBackendNotImplemented) as exc_info:
        backend.resolve({"authorization": "Bearer eyJ..."})
    msg = str(exc_info.value)
    assert "scaffold" in msg.lower()
    assert "authlib" in msg.lower() or "pyjwt" in msg.lower()


def test_oidc_carries_config_for_subclasses():
    """Adopters subclass + override resolve; config must be accessible."""
    backend = OIDCBackend(
        issuer="https://your-tenant.okta.com",
        audience="closegate-prod",
        jwks_url="https://your-tenant.okta.com/oauth2/.well-known/jwks.json",
    )
    assert backend.issuer == "https://your-tenant.okta.com"
    assert backend.audience == "closegate-prod"
    assert backend.jwks_url.endswith("jwks.json")


# ---------------------------------------------------------------------------
# Registry / factory
# ---------------------------------------------------------------------------


def test_get_auth_backend_defaults_to_header_trust(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_AUTH_BACKEND", raising=False)
    assert get_auth_backend().name == "header-trust"


def test_get_auth_backend_respects_env_var(monkeypatch):
    """OIDC isn't pre-registered — adopters subclass + register."""
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")
    assert get_auth_backend().name == "header-trust"


def test_get_auth_backend_unknown_raises():
    with pytest.raises(KeyError, match="Unknown auth backend"):
        get_auth_backend("mtls-fanciness")


def test_register_auth_backend_makes_custom_resolvable():
    class _DummyAuth:
        name = "dummy"

        def resolve(self, headers):
            return AuthResult(actor_id="human:dummy")

    dummy = _DummyAuth()
    register_auth_backend("dummy", dummy)
    try:
        assert get_auth_backend("dummy") is dummy
    finally:
        from closegate_agent import auth_backend as _ab

        _ab._BACKENDS.pop("dummy", None)
