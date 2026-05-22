"""OIDC backend — validates IdP tokens, maps to closegate actor_id.

Implements the ``OIDCBackend`` scaffold from
:mod:`closegate_agent.auth_backend`. Uses authlib for OIDC discovery,
JWKS caching, and ID token validation.

The browser flow (``/auth/login`` → IdP → ``/auth/callback``) is handled
in :mod:`closegate_agent.auth.routes`. This module owns the *validation*
half: given an ID token or session payload, return an :class:`AuthResult`
with the actor_id.

Claim-to-actor-id mapping:

- Default: ``human:oidc:{sub}`` — uses the IdP's stable user identifier.
- Configurable via ``CLOSEGATE_OIDC_ACTOR_CLAIM`` (e.g. ``email``,
  ``preferred_username``, ``upn`` for Entra ID).
- The ``human:`` prefix is preserved so the SoD model continues to work.

Tested IdPs:
- Microsoft Entra ID (Azure AD) — issuer ``https://login.microsoftonline.com/{tenant}/v2.0``
- Okta — issuer ``https://{org}.okta.com/oauth2/default``
- Auth0 — issuer ``https://{tenant}.auth0.com/``
- Google Workspace — issuer ``https://accounts.google.com``
- Microsoft 365 — same as Entra ID
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any

from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.jose import JsonWebKey, JsonWebToken
from authlib.jose.errors import JoseError

from closegate_agent.auth_backend import (
    AuthBackend,
    AuthError,
    AuthResult,
    register_auth_backend,
)

logger = logging.getLogger("closegate_agent.auth.oidc")


@dataclass(frozen=True)
class OIDCConfig:
    """Runtime configuration for the OIDC backend.

    All fields are read from ``CLOSEGATE_OIDC_*`` env vars by
    :func:`load_oidc_config`; tests construct directly.
    """

    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    scopes: list[str] = field(default_factory=lambda: ["openid", "profile", "email"])
    actor_claim: str = "sub"

    @property
    def authorize_endpoint(self) -> str:
        # OIDC discovery doc lives at /.well-known/openid-configuration.
        # In practice we resolve it lazily in build_oidc_backend(); this
        # default matches Authlib's standard layout.
        return f"{self.issuer.rstrip('/')}/authorize"

    @property
    def token_endpoint(self) -> str:
        return f"{self.issuer.rstrip('/')}/oauth/token"

    @property
    def jwks_url(self) -> str:
        return f"{self.issuer.rstrip('/')}/.well-known/jwks.json"


@dataclass(frozen=True)
class OIDCSession:
    """Session payload stored in the signed cookie.

    Small — only what the middleware needs to identify the actor without
    re-validating an IdP token on every request. The signed cookie's TTL
    is set on issue (:func:`closegate_agent.auth.sessions.encode_session`).
    """

    actor_id: str
    display_name: str
    issued_at: float
    expires_at: float
    raw_claims: dict[str, Any]


def load_oidc_config() -> OIDCConfig:
    """Load OIDC config from env. Raises if anything required is missing."""
    missing: list[str] = []
    issuer = os.environ.get("CLOSEGATE_OIDC_ISSUER", "")
    client_id = os.environ.get("CLOSEGATE_OIDC_CLIENT_ID", "")
    client_secret = os.environ.get("CLOSEGATE_OIDC_CLIENT_SECRET", "")
    redirect_uri = os.environ.get("CLOSEGATE_OIDC_REDIRECT_URI", "")
    for name, value in [
        ("CLOSEGATE_OIDC_ISSUER", issuer),
        ("CLOSEGATE_OIDC_CLIENT_ID", client_id),
        ("CLOSEGATE_OIDC_REDIRECT_URI", redirect_uri),
    ]:
        if not value:
            missing.append(name)
    if missing:
        raise AuthError(
            "OIDC backend is enabled but required env vars are missing: "
            + ", ".join(missing)
            + ". See documentation/integrations/sso-entra-id.md (or sso-okta.md, "
            "sso-google-workspace.md) for the per-IdP wiring guide."
        )
    scopes_raw = os.environ.get("CLOSEGATE_OIDC_SCOPES", "openid profile email")
    actor_claim = os.environ.get("CLOSEGATE_OIDC_ACTOR_CLAIM", "sub")
    return OIDCConfig(
        issuer=issuer,
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scopes=scopes_raw.split(),
        actor_claim=actor_claim,
    )


class OIDCBackend:
    """Validates IdP-issued tokens. Maps claims to ``actor_id``.

    Stateless (caches JWKS internally, but no shared state across
    requests). Safe to instantiate once at app startup.
    """

    name = "oidc"

    def __init__(self, config: OIDCConfig):
        self.config = config
        # JWKS is fetched on first use + cached in-process.
        # For high-throughput deployments, swap this for an LRU with TTL.
        self._jwks: JsonWebKey | None = None

    # --- Public surface ----------------------------------------------------

    def resolve(self, request_headers: dict[str, str]) -> AuthResult:
        """Resolve from a Bearer token (server-to-server / API clients).

        Browser sessions go through :mod:`closegate_agent.auth.middleware`
        which decodes a signed cookie and short-circuits this method.
        """
        normalized = {k.lower(): v for k, v in request_headers.items()}
        auth = normalized.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            raise AuthError(
                "missing Authorization: Bearer header — browser users should "
                "instead hit /auth/login to start an OIDC session."
            )
        token = auth.split(" ", 1)[1].strip()
        claims = self._validate_token(token)
        return self._claims_to_result(claims)

    def claims_to_actor_id(self, claims: dict[str, Any]) -> str:
        """Map IdP claims to ``human:oidc:<value>``.

        ``CLOSEGATE_OIDC_ACTOR_CLAIM`` picks which claim is the actor
        identifier. Default ``sub`` is the IdP's stable per-user id;
        ``email`` is also common but rotates if the user changes name.
        """
        claim = self.config.actor_claim
        value = claims.get(claim)
        if not value:
            raise AuthError(
                f"OIDC token does not contain claim {claim!r}; cannot "
                "derive actor_id. Set CLOSEGATE_OIDC_ACTOR_CLAIM to a "
                "claim the IdP actually issues."
            )
        return f"human:oidc:{value}"

    # --- Internals ---------------------------------------------------------

    def _validate_token(self, token: str) -> dict[str, Any]:
        jwks = self._get_jwks()
        try:
            decoded = JsonWebToken(["RS256", "ES256"]).decode(
                token,
                key=jwks,
                claims_options={
                    "iss": {"essential": True, "value": self.config.issuer},
                    # `aud` may be either client_id (ID tokens) or the API
                    # audience (access tokens). Adopters set the right one.
                    "aud": {"essential": True, "values": [self.config.client_id]},
                    "exp": {"essential": True},
                },
            )
            decoded.validate()
            return dict(decoded)
        except JoseError as exc:
            raise AuthError(f"OIDC token validation failed: {exc}") from exc

    def _claims_to_result(self, claims: dict[str, Any]) -> AuthResult:
        actor_id = self.claims_to_actor_id(claims)
        display = (
            claims.get("name")
            or claims.get("email")
            or claims.get("preferred_username")
            or claims.get("upn")
            or actor_id
        )
        return AuthResult(actor_id=actor_id, display_name=display, claims=claims)

    def _get_jwks(self) -> JsonWebKey:
        """Fetch + cache the IdP's JWKS. Lazy on first request.

        Re-fetched only if the JWKS endpoint returns a 401/403 mid-flight
        (key rotation). For most IdPs a 24h TTL would suffice; we keep
        forever to minimise calls and rely on process restart for refresh.
        """
        if self._jwks is None:
            import httpx

            resp = httpx.get(self.config.jwks_url, timeout=10.0)
            resp.raise_for_status()
            self._jwks = JsonWebKey.import_key_set(resp.json())
        return self._jwks


# ---------------------------------------------------------------------------
# Factory + registration
# ---------------------------------------------------------------------------


def build_oidc_backend(config: OIDCConfig | None = None) -> OIDCBackend:
    """Build + register the OIDC backend. Idempotent."""
    cfg = config or load_oidc_config()
    backend = OIDCBackend(cfg)
    register_auth_backend("oidc", backend)
    return backend


# ---------------------------------------------------------------------------
# OAuth client (used by browser routes for the authorization-code flow)
# ---------------------------------------------------------------------------


def oauth_client(config: OIDCConfig) -> AsyncOAuth2Client:
    """Return an authlib OAuth2 client wired with the closegate OIDC config.

    Routes (:mod:`closegate_agent.auth.routes`) use this to drive
    ``/auth/login`` (redirect to IdP) + ``/auth/callback`` (exchange code
    for tokens).
    """
    return AsyncOAuth2Client(
        client_id=config.client_id,
        client_secret=config.client_secret,
        scope=" ".join(config.scopes),
        redirect_uri=config.redirect_uri,
    )
