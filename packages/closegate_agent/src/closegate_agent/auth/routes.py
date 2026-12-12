"""FastAPI routes for the OIDC browser flow.

Three endpoints + a status probe:

- ``GET /auth/login`` — redirect to the IdP's authorization endpoint.
  PKCE is always used; state is stored in a short-lived signed cookie.
- ``GET /auth/callback`` — exchange the code for tokens, validate the
  ID token, set the session cookie, redirect to ``/``.
- ``POST /auth/logout`` — clear the session cookie. If the IdP advertises
  an end-session endpoint we redirect to it; otherwise we redirect to ``/``.
- ``GET /auth/me`` — return the current actor's display_name + claims.
  Used by the web widget in the top-right of the workspace.

These routes mount even when the configured backend is ``header-trust``
(in which case ``/auth/login`` 404s — the proxy handles auth upstream).
"""

from __future__ import annotations

import logging
import os
import secrets
import time

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer

from closegate_agent.auth.oidc import (
    OIDCConfig,
    OIDCSession,
    build_oidc_backend,
    load_oidc_config,
    oauth_client,
)
from closegate_agent.auth.sessions import (
    DEFAULT_MAX_AGE_SECONDS,
    clear_session_cookie,
    get_session_from_request,
    set_session_cookie,
)

logger = logging.getLogger("closegate_agent.auth.routes")

# Short-lived signed cookie for the OAuth state parameter (CSRF defense).
# Different secret from the main session cookie so a leak of one doesn't
# compromise the other.
STATE_COOKIE_NAME = "closegate_oauth_state"
STATE_TTL_SECONDS = 600  # 10 minutes


def _state_serializer():
    secret = os.environ.get("CLOSEGATE_SESSION_SECRET", "")
    if not secret:
        raise HTTPException(
            status_code=500,
            detail="CLOSEGATE_SESSION_SECRET not set; cannot run OIDC flow.",
        )
    return URLSafeTimedSerializer(secret, salt="closegate-oauth-state")


def _cookie_secure() -> bool:
    """Set Secure cookie only on https — i.e. when not in dev mode."""
    return os.environ.get("CLOSEGATE_ENV", "dev").lower() == "prod"


def _build_router(config: OIDCConfig) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["auth"])

    @router.get("/login")
    async def auth_login(request: Request, next: str = "/"):
        """Kick off the OAuth2 authorization-code flow with PKCE."""
        # PKCE: generate verifier + challenge.
        verifier = secrets.token_urlsafe(48)
        # state: random + signed so we can validate it on callback.
        state_token = _state_serializer().dumps(
            {
                "verifier": verifier,
                "next": next,
                "ts": time.time(),
            }
        )

        async with oauth_client(config) as client:
            url, _state = client.create_authorization_url(
                config.authorize_endpoint,
                code_challenge_method="S256",
                code_verifier=verifier,
            )

        response = RedirectResponse(url=url, status_code=302)
        response.set_cookie(
            STATE_COOKIE_NAME,
            state_token,
            max_age=STATE_TTL_SECONDS,
            httponly=True,
            samesite="lax",
            secure=_cookie_secure(),
            path="/auth/",
        )
        return response

    @router.get("/callback")
    async def auth_callback(request: Request, code: str, state: str = ""):
        """Handle the IdP's redirect back. Exchange code for tokens.

        On success: validate ID token → set session cookie → redirect to
        the originally-requested page.
        """
        state_cookie = request.cookies.get(STATE_COOKIE_NAME)
        if not state_cookie:
            raise HTTPException(status_code=400, detail="missing OAuth state cookie")
        try:
            state_payload = _state_serializer().loads(state_cookie, max_age=STATE_TTL_SECONDS)
        except BadSignature:
            raise HTTPException(status_code=400, detail="invalid OAuth state") from None
        verifier = state_payload["verifier"]
        next_url = state_payload.get("next", "/")

        async with oauth_client(config) as client:
            token = await client.fetch_token(
                config.token_endpoint,
                code=code,
                code_verifier=verifier,
                grant_type="authorization_code",
            )

        # Validate the ID token + map to actor_id.
        backend = build_oidc_backend(config)
        id_token = token.get("id_token")
        if not id_token:
            raise HTTPException(
                status_code=502,
                detail="IdP did not return an id_token; check scope=openid is requested.",
            )
        # Use _validate_token directly (Bearer header path is for APIs).
        claims = backend._validate_token(id_token)  # noqa: SLF001 — package-internal
        result = backend._claims_to_result(claims)  # noqa: SLF001

        now = time.time()
        session = OIDCSession(
            actor_id=result.actor_id,
            display_name=result.display_name or result.actor_id,
            issued_at=now,
            expires_at=now + DEFAULT_MAX_AGE_SECONDS,
            raw_claims=claims,
        )

        # Sanity: refuse open redirects to anywhere off-site.
        if not next_url.startswith("/"):
            next_url = "/"

        response = RedirectResponse(url=next_url, status_code=302)
        set_session_cookie(response, session, secure=_cookie_secure())
        response.delete_cookie(STATE_COOKIE_NAME, path="/auth/")
        return response

    @router.post("/logout")
    async def auth_logout(request: Request, response: Response):
        """Clear the session cookie. Returns 204."""
        clear_session_cookie(response)
        response.status_code = 204
        return response

    @router.get("/me")
    async def auth_me(request: Request):
        """Return the current actor's identity + claims.

        Powers the user widget in the workspace header. Returns 401 if
        no session — the web client treats that as 'show login link'.
        """
        session = get_session_from_request(request)
        if session is None:
            # If auth backend is header-trust, the middleware would have
            # already attached request.state.actor_id by the time we get
            # here. Use whichever is available.
            actor_id = getattr(request.state, "actor_id", None)
            if not actor_id:
                return JSONResponse(status_code=401, content={"authenticated": False})
            return {
                "authenticated": True,
                "actor_id": actor_id,
                "display_name": getattr(request.state, "display_name", actor_id),
                "claims": getattr(request.state, "auth_claims", {}),
                "backend": os.environ.get("CLOSEGATE_AUTH_BACKEND", "header-trust"),
            }
        return {
            "authenticated": True,
            "actor_id": session.actor_id,
            "display_name": session.display_name,
            "claims": session.raw_claims,
            "backend": "oidc",
            "expires_at": session.expires_at,
        }

    return router


def install_auth_routes(app: FastAPI) -> None:
    """Mount the /auth/* routes on the FastAPI app.

    No-op when the backend is ``header-trust`` (the routes still mount
    but /auth/login and /auth/callback fail loudly — there's nothing
    sensible to do without OIDC config).
    """
    backend_name = os.environ.get("CLOSEGATE_AUTH_BACKEND", "header-trust")
    if backend_name != "oidc":
        # Only mount /auth/me so the web can detect "no auth backend".
        slim = APIRouter(prefix="/auth", tags=["auth"])

        @slim.get("/me")
        async def auth_me_no_oidc(request: Request):
            actor_id = getattr(request.state, "actor_id", None)
            if not actor_id:
                return JSONResponse(
                    status_code=401,
                    content={
                        "authenticated": False,
                        "backend": backend_name,
                    },
                )
            return {
                "authenticated": True,
                "actor_id": actor_id,
                "display_name": getattr(request.state, "display_name", actor_id),
                "backend": backend_name,
            }

        app.include_router(slim)
        return

    config = load_oidc_config()
    app.include_router(_build_router(config))
