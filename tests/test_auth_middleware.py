"""closegate_agent.auth.middleware — request-level auth enforcement tests."""

from __future__ import annotations

import pytest
from closegate_agent.auth.middleware import _is_public, install_auth_middleware
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

# --- Public-path classifier (pure function) --------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/healthz",
        "/auth/login",
        "/auth/callback",
        "/auth/me",
        "/static/main.css",
        "/favicon.ico",
        "/docs",
        "/openapi.json",
    ],
)
def test_is_public_recognises_known_paths(path):
    assert _is_public(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/status",
        "/exceptions",
        "/match/abc-123",
        "/ap/invoices",
        "/api/something",
    ],
)
def test_is_public_rejects_protected_paths(path):
    assert _is_public(path) is False


# --- Middleware behavior on a stub FastAPI app -----------------------------


def _app_with_state_echo() -> FastAPI:
    """Stub app that echoes request.state.actor_id back for assertions."""
    app = FastAPI()

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/who")
    def who(request: Request):
        return {
            "actor_id": getattr(request.state, "actor_id", None),
            "display_name": getattr(request.state, "display_name", None),
        }

    install_auth_middleware(app)
    return app


def test_public_path_bypasses_auth():
    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get("/healthz")
    assert r.status_code == 200


def test_dev_env_falls_back_to_demo_actor(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_ENV", "dev")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")
    monkeypatch.delenv("CLOSEGATE_DEMO_HUMAN_ACTOR", raising=False)

    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get("/who")
    assert r.status_code == 200, r.text
    assert r.json()["actor_id"] == "human:demo-user"
    assert r.json()["display_name"] == "Demo User"


def test_dev_env_honours_demo_actor_override(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_ENV", "dev")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")
    monkeypatch.setenv("CLOSEGATE_DEMO_HUMAN_ACTOR", "human:alice")

    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get("/who")
    assert r.status_code == 200
    assert r.json()["actor_id"] == "human:alice"


def test_prod_env_refuses_unauthenticated(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_ENV", "prod")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")

    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get("/who")
    assert r.status_code == 401


def test_header_trust_passes_actor_through(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_ENV", "prod")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")

    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get("/who", headers={"X-Actor-Id": "human:bob"})
    assert r.status_code == 200
    assert r.json()["actor_id"] == "human:bob"


def test_html_request_redirects_to_login_in_prod(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_ENV", "prod")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")

    app = _app_with_state_echo()
    client = TestClient(app)
    r = client.get(
        "/who",
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert r.headers["location"] == "/auth/login"
