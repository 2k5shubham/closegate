"""FastAPI auth middleware — resolves every request to an actor_id.

Runs after FastAPI's routing layer parses the request but before the
view handler runs. The resolved ``actor_id`` (and full :class:`AuthResult`
when available) lands on ``request.state`` for downstream handlers.

Public paths (no auth required, no actor binding):

- ``/healthz`` — health probes
- ``/auth/*`` — the OIDC login dance
- ``/static/*`` — bundled assets when running standalone

Everything else requires auth. The backend (header-trust or oidc) is
resolved via :func:`closegate_agent.auth_backend.get_auth_backend`.
"""

from __future__ import annotations

import logging
import os
from typing import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.types import ASGIApp

from closegate_agent.auth.sessions import get_session_from_request
from closegate_agent.auth_backend import AuthError, AuthResult, get_auth_backend

logger = logging.getLogger("closegate_agent.auth.middleware")

# Paths that bypass auth entirely. Order matters — first-match wins.
PUBLIC_PATH_PREFIXES = (
    "/healthz",
    "/auth/",
    "/static/",
    "/favicon.ico",
    "/docs",         # FastAPI auto-docs
    "/openapi.json",
    "/redoc",
)


def _is_public(path: str) -> bool:
    return any(path == p.rstrip("/") or path.startswith(p) for p in PUBLIC_PATH_PREFIXES)


def install_auth_middleware(app: FastAPI) -> None:
    """Install the auth middleware. Idempotent (safe to call twice)."""
    backend_name = os.environ.get("CLOSEGATE_AUTH_BACKEND", "header-trust")

    @app.middleware("http")
    async def auth_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        if _is_public(path):
            return await call_next(request)

        # 1. Browser session via signed cookie (the OIDC happy path).
        session = get_session_from_request(request)
        if session is not None:
            request.state.actor_id = session.actor_id
            request.state.display_name = session.display_name
            request.state.auth_claims = session.raw_claims
            return await call_next(request)

        # 2. Header-trust / OIDC bearer fallback (server-to-server / API).
        try:
            backend = get_auth_backend(backend_name)
            result: AuthResult = backend.resolve(dict(request.headers))
            request.state.actor_id = result.actor_id
            request.state.display_name = result.display_name or result.actor_id
            request.state.auth_claims = result.claims or {}
            return await call_next(request)
        except AuthError as exc:
            # 3. Dev/demo fallback: when CLOSEGATE_ENV=dev AND the backend
            # is header-trust (M0-M5 default), allow unauthenticated
            # requests through as the demo actor. This keeps `make demo`
            # and the test suite working without a proxy / cookie. In
            # staging/prod we refuse — operators get explicit signal
            # that auth isn't wired.
            env = os.environ.get("CLOSEGATE_ENV", "dev").lower()
            if env == "dev" and backend_name == "header-trust":
                request.state.actor_id = os.environ.get(
                    "CLOSEGATE_DEMO_HUMAN_ACTOR", "human:demo-user"
                )
                request.state.display_name = "Demo User"
                request.state.auth_claims = {}
                return await call_next(request)

            logger.info("auth refused %s %s: %s", request.method, path, exc)
            # For browser requests, redirect to /auth/login (so the IdP
            # round-trip kicks off). For API requests, 401 JSON.
            accept = request.headers.get("accept", "").lower()
            if "text/html" in accept:
                return RedirectResponse(url="/auth/login", status_code=302)
            return JSONResponse(
                status_code=401,
                content={"detail": str(exc), "backend": backend_name},
            )
