"""Auth backend abstraction (v1.0 readiness — Phase 2).

closegate's web workspace and agent service have always trusted the
``X-Actor-Id`` header to identify the calling user. That's correct
for the M0-M5 reference deployments — the workspace runs inside the
adopter's network behind a reverse proxy that authenticates the user
upstream + injects the header. The trust boundary is the proxy, not
closegate.

For v1.0 we ship the **trust model as an explicit Protocol** so
adopters can swap in an OIDC-aware backend without monkey-patching
the agent service. Two implementations:

- :class:`HeaderTrustBackend` — current default; trusts a configured
  HTTP header (default ``X-Actor-Id``). Suitable for reverse-proxy
  deployments where the proxy validates the upstream IdP and sets
  the header.
- :class:`OIDCBackend` — **scaffold** for adopters who want to
  validate an OAuth 2.0 / OIDC bearer token at the closegate edge
  (no reverse proxy in the trust path). Protocol-conformant; the
  bearer-validation logic raises ``NotImplementedError`` until
  adopters wire it.

Adopters extend by subclassing :class:`AuthBackend` for backends
closegate doesn't ship out of the box (mTLS client-cert
authentication, custom session-cookie validation, etc.).

The trust boundary is documented in ``SECURITY.md`` — there is one
correct deployment topology per backend, and getting it wrong (e.g.
exposing :class:`HeaderTrustBackend` to the open internet) is a
critical security misconfiguration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthResult:
    """The result of resolving a request to an actor.

    ``actor_id`` is the canonical identifier used everywhere downstream
    (audit log, SoD checks, the contextvar). ``display_name`` is the
    human-readable label shown in the UI. ``claims`` is the raw
    upstream auth payload (JWT claims, header values, etc.) for
    diagnostic logging — never used for authorization decisions.
    """

    actor_id: str
    display_name: str | None = None
    claims: dict[str, Any] | None = None


class AuthError(RuntimeError):
    """Raised when authentication fails. The agent converts to HTTP 401."""


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class AuthBackend(Protocol):
    """The v1.0 AuthBackend Protocol every backend implements.

    Stateless and side-effect-free — implementations may cache
    upstream JWKS / public keys internally but must not write to
    closegate's stores. The auth backend's only job is to turn
    "this HTTP request" into "this actor_id" or raise.
    """

    name: str

    def resolve(self, request_headers: dict[str, str]) -> AuthResult:
        """Resolve a request to an :class:`AuthResult`.

        ``request_headers`` is a case-insensitive dict of HTTP headers
        (the agent service's FastAPI middleware normalises before
        calling). Implementations should raise :class:`AuthError`
        with a public-safe message on any failure.
        """
        ...


# ---------------------------------------------------------------------------
# HeaderTrustBackend — the current default
# ---------------------------------------------------------------------------


class HeaderTrustBackend:
    """Trust a configured HTTP header to identify the actor.

    This is closegate's default and what every M0-M5 deployment has
    been doing implicitly. **The header must be set by trusted
    upstream code** — typically a reverse proxy (nginx, Envoy,
    Cloudflare Access, AWS ALB with IAM) that validates an OIDC
    session and injects the actor id on the way in.

    Two env vars tune this without subclassing:

    - ``CLOSEGATE_HEADER_TRUST_HEADER`` — which HTTP header carries
      the actor identity. Default ``x-actor-id``. Override when fronted
      by Cloudflare Access (``cf-access-authenticated-user-email``),
      oauth2-proxy (``x-auth-request-email``), or an ingress that uses
      a different convention.
    - ``CLOSEGATE_HEADER_TRUST_PREFIX`` — when the upstream header
      carries a bare value (e.g. an email) instead of a prefixed actor
      id, this prefix is prepended. Default ``human:proxy``. Set to
      empty string to disable auto-prefixing and require an explicit
      ``human:*``/``llm:*``/``engine:*`` prefix in the header.

    **Security**: if you deploy this backend with the agent service
    exposed directly to the open internet, anyone can set these
    headers and you have **no authentication at all**. See SECURITY.md
    for the deployment topology guidance.
    """

    name = "header-trust"

    # Known actor-id prefixes. The SoD model classifies actors by these.
    _KNOWN_PREFIXES = frozenset({"human", "llm", "engine"})

    def __init__(
        self,
        *,
        header: str | None = None,
        auto_prefix: str | None = None,
    ):
        import os
        # Header name: explicit arg → env var → default.
        resolved_header = header or os.environ.get(
            "CLOSEGATE_HEADER_TRUST_HEADER", "x-actor-id"
        )
        self.header = resolved_header.lower()
        # Auto-prefix for bare values (Cloudflare Access etc. send
        # bare emails). None → read env; empty string disables.
        if auto_prefix is None:
            auto_prefix = os.environ.get(
                "CLOSEGATE_HEADER_TRUST_PREFIX", "human:proxy"
            )
        self.auto_prefix = auto_prefix

    def resolve(self, request_headers: dict[str, str]) -> AuthResult:
        # Headers come in case-insensitive from FastAPI; normalize lookup.
        normalized = {k.lower(): v for k, v in request_headers.items()}
        actor_id = normalized.get(self.header)
        if not actor_id:
            raise AuthError(
                f"missing required {self.header} header — see "
                "https://docs.closegate.dev/about/security-review/ for the "
                "expected deployment topology"
            )
        # If the value already carries a recognised prefix, accept as-is.
        # If it has a colon but the segment isn't `human`/`llm`/`engine`,
        # the upstream auth layer is malformed — refuse rather than
        # silently re-prefix, since that would hide bugs.
        # Only auto-prefix truly "bare" values (no colon): emails from
        # Cloudflare Access (`Cf-Access-Authenticated-User-Email`),
        # oauth2-proxy (`X-Auth-Request-Email`), or plain UID headers.
        first_segment = actor_id.split(":", 1)[0]
        if first_segment in self._KNOWN_PREFIXES:
            return AuthResult(actor_id=actor_id, display_name=actor_id)
        if ":" in actor_id:
            raise AuthError(
                f"actor_id {actor_id!r} has no recognised prefix; expected "
                "human:* / llm:* / engine:*. (Bare upstream values like "
                "emails are auto-prefixed; this value already carries a "
                "colon-separated structure that doesn't match the SoD "
                "model — fix the upstream auth layer.)"
            )
        if not self.auto_prefix:
            raise AuthError(
                f"actor_id {actor_id!r} has no recognised prefix; expected "
                "human:* / llm:* / engine:*. To accept bare upstream values, "
                "set CLOSEGATE_HEADER_TRUST_PREFIX (default 'human:proxy')."
            )
        prefixed = f"{self.auto_prefix}:{actor_id}"
        return AuthResult(actor_id=prefixed, display_name=actor_id)


# ---------------------------------------------------------------------------
# OIDCBackend — scaffold (v1.x adopter task)
# ---------------------------------------------------------------------------


class OIDCBackendNotImplemented(NotImplementedError):
    """Raised by :class:`OIDCBackend` until adopters wire it."""


class OIDCBackend:
    """Validate an OAuth 2.0 / OIDC bearer token at the closegate edge.

    Use when the agent service is exposed to the open internet (no
    reverse proxy in the trust path) and you want closegate to
    validate the upstream IdP's token directly.

    Wiring (adopter task):

    1. Pick an IdP (Auth0, Okta, Cognito, Entra, Google Workspace,
       Microsoft 365 — any OIDC-compliant provider).
    2. Register a closegate "API" client; note the ``issuer``,
       ``audience``, and JWKS URL.
    3. ``pip install authlib`` or ``pyjwt[crypto]`` for the JWT
       validation library.
    4. Subclass :class:`OIDCBackend` and override :meth:`resolve` to:

       - Read the ``Authorization: Bearer <token>`` header
       - Fetch + cache the IdP's JWKS public keys
       - Verify the token signature + issuer + audience + expiry
       - Map the token's ``sub`` claim to closegate's ``actor_id``
         (typically prefix with ``human:`` for end users; the prefix
         convention is what the SoD model relies on)

    5. Configure the agent service to use the OIDC backend instead
       of the header-trust default:

       .. code-block:: python

          from closegate_agent.auth_backend import OIDCBackend
          backend = MyOIDCBackend(
              issuer="https://your-tenant.okta.com",
              audience="closegate-prod",
              jwks_url="https://your-tenant.okta.com/oauth2/.well-known/jwks.json",
          )
    """

    name = "oidc"

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
    ):
        self.issuer = issuer
        self.audience = audience
        self.jwks_url = jwks_url

    def resolve(self, request_headers: dict[str, str]) -> AuthResult:
        raise OIDCBackendNotImplemented(
            "OIDCBackend.resolve is a scaffold. Subclass and wire token "
            "validation via authlib / pyjwt — see the module docstring "
            "for the canonical pattern and SECURITY.md for the trust "
            "boundary guidance."
        )


# ---------------------------------------------------------------------------
# Registry / factory
# ---------------------------------------------------------------------------


_BACKENDS: dict[str, Any] = {
    # header-trust intentionally NOT pre-instantiated — it reads env vars
    # (CLOSEGATE_HEADER_TRUST_HEADER, CLOSEGATE_HEADER_TRUST_PREFIX) at
    # construction time, and we want late binding so docker-compose /
    # tests can change them after import. See `get_auth_backend()`.
    #
    # OIDC also isn't pre-instantiated — it needs issuer / audience /
    # jwks_url; adopters instantiate explicitly via subclassing.
}


def register_auth_backend(name: str, backend: AuthBackend) -> None:
    """Register a custom auth backend (mTLS, session-cookie, custom HMAC...)."""
    _BACKENDS[name] = backend


def get_auth_backend(name: str | None = None) -> AuthBackend:
    """Resolve an auth backend by name.

    If ``name`` is None, reads ``CLOSEGATE_AUTH_BACKEND`` from the
    environment, defaulting to ``header-trust`` (the current default).

    `header-trust` is constructed fresh on each call so env-driven
    config (`CLOSEGATE_HEADER_TRUST_HEADER` etc.) takes effect at
    request time, not at import time. Other backends remain singletons
    once registered via :func:`register_auth_backend`.
    """
    import os

    resolved = name or os.environ.get("CLOSEGATE_AUTH_BACKEND", "header-trust")
    if resolved == "header-trust":
        return HeaderTrustBackend()  # fresh each time; reads env in __init__
    if resolved not in _BACKENDS:
        raise KeyError(
            f"Unknown auth backend {resolved!r}. "
            f"Registered: {sorted(['header-trust', *_BACKENDS])}. "
            f"Adopters subclass + register via register_auth_backend()."
        )
    return _BACKENDS[resolved]
