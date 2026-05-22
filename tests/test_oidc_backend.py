"""closegate_agent.auth.oidc — OIDC backend unit tests.

Validation paths covered: missing claim, expired token, wrong issuer,
wrong audience, valid token → AuthResult. JWKS fetch is mocked to keep
tests offline.
"""

from __future__ import annotations

import json
import time
from typing import Any
from unittest.mock import patch

import pytest
from authlib.jose import JsonWebKey, JsonWebToken

from closegate_agent.auth.oidc import OIDCBackend, OIDCConfig
from closegate_agent.auth_backend import AuthError


# --- Fixtures: a self-signed RSA key + token forge --------------------------


@pytest.fixture(scope="module")
def jwks_pair():
    """Generate a single RSA key + the matching JWKS for the test IdP."""
    key = JsonWebKey.generate_key(kty="RSA", crv_or_size=2048, is_private=True)
    public_jwks = {"keys": [key.as_dict(is_private=False)]}
    return key, public_jwks


@pytest.fixture
def config():
    return OIDCConfig(
        issuer="https://test-idp.example.com",
        client_id="closegate-test",
        client_secret="topsecret",
        redirect_uri="https://app.example.com/auth/callback",
        scopes=["openid", "profile", "email"],
        actor_claim="sub",
    )


def _mint_token(key, *, claims_override: dict | None = None, expires_in: int = 3600) -> str:
    """Sign a JWT with our test key. Defaults to a happy-path claim set."""
    now = int(time.time())
    claims = {
        "iss": "https://test-idp.example.com",
        "aud": "closegate-test",
        "sub": "user-42",
        "email": "alice@example.com",
        "name": "Alice Controller",
        "iat": now,
        "exp": now + expires_in,
    }
    if claims_override:
        claims.update(claims_override)
    header = {"alg": "RS256"}
    return JsonWebToken(["RS256"]).encode(header, claims, key).decode("utf-8")


@pytest.fixture
def backend(config, jwks_pair, monkeypatch):
    """OIDCBackend with JWKS pre-loaded — avoids network during tests."""
    _key, jwks = jwks_pair
    b = OIDCBackend(config)
    b._jwks = JsonWebKey.import_key_set(jwks)
    return b


# --- Happy path -------------------------------------------------------------


def test_resolve_valid_bearer_token_returns_actor(backend, jwks_pair, config):
    key, _ = jwks_pair
    token = _mint_token(key)
    result = backend.resolve({"Authorization": f"Bearer {token}"})
    assert result.actor_id == "human:oidc:user-42"
    assert result.display_name == "Alice Controller"
    assert result.claims is not None
    assert result.claims["email"] == "alice@example.com"


def test_actor_claim_override_picks_email(jwks_pair, config):
    key, jwks = jwks_pair
    cfg = OIDCConfig(
        issuer=config.issuer, client_id=config.client_id,
        client_secret=config.client_secret, redirect_uri=config.redirect_uri,
        actor_claim="email",
    )
    b = OIDCBackend(cfg)
    b._jwks = JsonWebKey.import_key_set(jwks)
    token = _mint_token(key)
    result = b.resolve({"Authorization": f"Bearer {token}"})
    assert result.actor_id == "human:oidc:alice@example.com"


# --- Missing / malformed -----------------------------------------------------


def test_missing_authorization_header_refuses(backend):
    with pytest.raises(AuthError, match="missing Authorization"):
        backend.resolve({})


def test_non_bearer_auth_refuses(backend):
    with pytest.raises(AuthError, match="missing Authorization"):
        backend.resolve({"Authorization": "Basic abcd"})


# --- Token validation failures ----------------------------------------------


def test_expired_token_refuses(backend, jwks_pair):
    key, _ = jwks_pair
    token = _mint_token(key, expires_in=-60)
    with pytest.raises(AuthError, match="OIDC token validation failed"):
        backend.resolve({"Authorization": f"Bearer {token}"})


def test_wrong_issuer_refuses(backend, jwks_pair):
    key, _ = jwks_pair
    token = _mint_token(key, claims_override={"iss": "https://attacker.example.com"})
    with pytest.raises(AuthError, match="OIDC token validation failed"):
        backend.resolve({"Authorization": f"Bearer {token}"})


def test_wrong_audience_refuses(backend, jwks_pair):
    key, _ = jwks_pair
    token = _mint_token(key, claims_override={"aud": "other-client"})
    with pytest.raises(AuthError, match="OIDC token validation failed"):
        backend.resolve({"Authorization": f"Bearer {token}"})


# --- claims_to_actor_id -----------------------------------------------------


def test_claims_to_actor_id_missing_claim_refuses(backend):
    with pytest.raises(AuthError, match="does not contain claim"):
        backend.claims_to_actor_id({"email": "noone@example.com"})  # no `sub`


def test_claims_to_actor_id_preserves_human_prefix(backend):
    actor = backend.claims_to_actor_id({"sub": "abc-123"})
    assert actor.startswith("human:")
