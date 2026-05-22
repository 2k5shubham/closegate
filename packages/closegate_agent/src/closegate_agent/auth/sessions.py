"""Signed-cookie sessions for the closegate browser flow.

We don't run a database-backed session store. Sessions live in a single
encrypted cookie signed with ``itsdangerous`` — fast, stateless, and
revocation is "rotate the secret to log everyone out."

Schema:

    cookie name:   closegate_session
    cookie value:  itsdangerous-signed JSON of {actor_id, display_name,
                   issued_at, expires_at, raw_claims}
    max age:       configurable, default 8 hours (an enterprise workday)

The cookie is HttpOnly + Secure (in prod) + SameSite=Lax.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict

from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from closegate_agent.auth.oidc import OIDCSession

logger = logging.getLogger("closegate_agent.auth.sessions")

SESSION_COOKIE_NAME = "closegate_session"
DEFAULT_MAX_AGE_SECONDS = 8 * 60 * 60  # 8 hours; a workday


def _serializer() -> URLSafeTimedSerializer:
    """Lazy-load the serializer using ``CLOSEGATE_SESSION_SECRET``.

    Adopters rotate the secret to invalidate every active session
    (deploy a new value + restart). Generate one with::

        python -c "import secrets; print(secrets.token_hex(32))"
    """
    secret = os.environ.get("CLOSEGATE_SESSION_SECRET", "")
    if not secret:
        raise RuntimeError(
            "CLOSEGATE_SESSION_SECRET not set. Generate one with "
            "`python -c 'import secrets; print(secrets.token_hex(32))'` "
            "and add to your .env. Rotate to log everyone out."
        )
    return URLSafeTimedSerializer(secret, salt="closegate-session")


def encode_session(session: OIDCSession) -> str:
    """Serialize + sign a session for the cookie value."""
    payload = asdict(session)
    return _serializer().dumps(payload)


def decode_session(token: str, max_age: int = DEFAULT_MAX_AGE_SECONDS) -> OIDCSession:
    """Verify + decode a cookie value. Raises HTTPException(401) on failure."""
    try:
        data = _serializer().loads(token, max_age=max_age)
    except SignatureExpired:
        raise HTTPException(status_code=401, detail="session expired")
    except BadSignature:
        raise HTTPException(status_code=401, detail="invalid session signature")
    return OIDCSession(**data)


def set_session_cookie(
    response: Response,
    session: OIDCSession,
    *,
    secure: bool = True,
    max_age: int = DEFAULT_MAX_AGE_SECONDS,
) -> None:
    """Stamp the session cookie onto an HTTP response.

    ``secure=True`` requires HTTPS in production. Set to False in dev
    where the workspace runs over http://localhost.
    """
    response.set_cookie(
        SESSION_COOKIE_NAME,
        encode_session(session),
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Wipe the session cookie. Called by /auth/logout."""
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")


def get_session_from_request(request: Request) -> OIDCSession | None:
    """Read + decode the session cookie. Returns None if missing.

    Returns None (not 401) so unauthenticated requests can be routed to
    /auth/login by the middleware rather than rejected outright. Public
    paths (/healthz, /auth/*) bypass this entirely.
    """
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        return decode_session(token)
    except HTTPException:
        return None
