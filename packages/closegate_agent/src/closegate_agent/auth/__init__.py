"""closegate auth — OIDC + session + middleware for the agent service.

This package implements the actual OIDC flow that
:mod:`closegate_agent.auth_backend.OIDCBackend` scaffolded for in M1.

Three pieces:

- :mod:`oidc` — the :class:`OIDCBackend` implementation: token validation,
  JWKS caching, claim-to-actor-id mapping.
- :mod:`routes` — FastAPI routes for the browser-side OAuth2/OIDC flow:
  ``/auth/login``, ``/auth/callback``, ``/auth/logout``, ``/auth/me``.
- :mod:`sessions` — signed cookie + per-request actor binding.
- :mod:`middleware` — installs the auth backend on every request, sets
  ``request.state.actor_id`` so downstream handlers don't repeat the work.

The auth backend choice is driven by ``CLOSEGATE_AUTH_BACKEND``:
``header-trust`` (reverse-proxy mode, M0-M5 default) or ``oidc``.
"""

from closegate_agent.auth.oidc import OIDCConfig, OIDCSession, build_oidc_backend
from closegate_agent.auth.routes import install_auth_routes
from closegate_agent.auth.middleware import install_auth_middleware

__all__ = [
    "OIDCConfig",
    "OIDCSession",
    "build_oidc_backend",
    "install_auth_routes",
    "install_auth_middleware",
]
