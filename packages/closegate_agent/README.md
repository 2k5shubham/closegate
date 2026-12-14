# closegate-agent — FastAPI + Claude Agent SDK + OIDC SSO for finance AI agents

[![PyPI](https://img.shields.io/pypi/v/closegate-agent.svg)](https://pypi.org/project/closegate-agent/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://pypi.org/project/closegate-agent/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/esploro-group/closegate/blob/main/LICENSE)
[![Framework: FastAPI](https://img.shields.io/badge/framework-FastAPI-009688.svg)](https://fastapi.tiangolo.com)
[![Docs](https://img.shields.io/badge/docs-docs.esploro.group-blue.svg)](https://docs.esploro.group/closegate/)

**`closegate-agent` is the open-source FastAPI service that wraps [closegate-engine](https://pypi.org/project/closegate-engine/) for natural-language reconciliation, human-in-the-loop (HITL) approval inboxes, and enterprise single sign-on (SSO).** Plug your IdP (Microsoft Entra ID / Azure AD, Okta, Auth0, Google Workspace, Microsoft 365, or any OIDC provider) into a Claude-powered finance AI agent in under 10 minutes.

It's the HITL + agent-loop half of the [closegate](https://github.com/esploro-group/closegate) framework — packaged for adopters who want a turn-key REST surface in front of the MCP server.

## Install

`closegate-agent` is not on PyPI yet (it ships with the 0.1.1 release, [#3](https://github.com/esploro-group/closegate/issues/3)). Until
then, install it from a clone of the repository, which also gives you the engine and the
policy package it depends on:

```sh
git clone https://github.com/esploro-group/closegate && cd closegate
uv sync --all-packages
uv run closegate-agent serve --port 8000
```

After the release, `pip install closegate-agent` and `uvx closegate-agent serve --port 8000`
work.

Or Docker (images are not published yet, [#6](https://github.com/esploro-group/closegate/issues/6); build one from
[`deploy/`](https://github.com/esploro-group/closegate/blob/main/deploy/README.md)):

```sh
docker run --rm -p 8000:8000 \
  -e CLOSEGATE_ENGINE_MCP_URL=http://engine:8001/mcp \
  -e CLOSEGATE_AUTH_BACKEND=oidc \
  -e CLOSEGATE_OIDC_ISSUER=https://login.microsoftonline.com/<tenant>/v2.0 \
  -e CLOSEGATE_OIDC_CLIENT_ID=<client-id> \
  -e CLOSEGATE_OIDC_CLIENT_SECRET=<secret> \
  ghcr.io/esploro-group/closegate-agent:0.1.0
```

Python 3.12+. Built on **FastAPI**, **Uvicorn**, the **[Claude Agent SDK](https://docs.anthropic.com/en/api/agent-sdk-python)**, **authlib** (OIDC), and **itsdangerous** (signed session cookies).

## Quick start — agent loop in one command

```sh
export ANTHROPIC_API_KEY=sk-ant-...                          # or CLOSEGATE_LIVE_LLM=0 for canned-response mode
export CLOSEGATE_ENGINE_MCP_URL=http://127.0.0.1:8001/mcp    # point at your closegate-engine instance
closegate-agent serve --port 8000
```

In another terminal:

```sh
closegate-agent session new                                  # mint a session id
closegate-agent chat -s <session> "run the March recon pass and show me what auto-confirmed"
closegate-agent approvals list -s <session>                  # pending HITL approvals
```

Or hit the REST API directly:

```http
POST /api/agent/messages          → natural-language interaction (Claude Agent SDK)
GET  /api/inbox/escalations       → HITL approval queue
POST /api/inbox/escalations/{id}/resolve   → confirm / reject / withdraw (SoD enforced)
GET  /auth/me                     → current actor identity
GET  /healthz                     → liveness probe
```

## Enterprise SSO — two backends

`closegate-agent` ships two production-ready authentication backends, switched via `CLOSEGATE_AUTH_BACKEND`:

### `header-trust` (default) — trust a reverse proxy upstream

Best fit when you already run Cloudflare Access, oauth2-proxy, Pomerium, AWS ALB with IAM auth, or any reverse proxy that authenticates the user and sets a per-user header. closegate reads `X-Actor-Id` (configurable via `CLOSEGATE_HEADER_TRUST_HEADER`).

```sh
CLOSEGATE_AUTH_BACKEND=header-trust
CLOSEGATE_HEADER_TRUST_HEADER=Cf-Access-Authenticated-User-Email   # Cloudflare Access
CLOSEGATE_HEADER_TRUST_PREFIX=human:                                 # prepend to user value
```

### `oidc` — validate IdP tokens at the agent edge

Best fit when you want closegate to handle the OIDC dance directly. Works with **Microsoft Entra ID (Azure AD), Okta, Auth0, Google Workspace, Microsoft 365**, and any RFC-compliant OIDC provider. closegate uses [authlib](https://docs.authlib.org) for discovery, JWKS caching, and ID-token validation; signed session cookies via [itsdangerous](https://itsdangerous.palletsprojects.com).

```sh
CLOSEGATE_AUTH_BACKEND=oidc
CLOSEGATE_OIDC_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0
CLOSEGATE_OIDC_CLIENT_ID=<application-(client)-id>
CLOSEGATE_OIDC_CLIENT_SECRET=<client-secret>
CLOSEGATE_OIDC_REDIRECT_URI=https://closegate.example.com/auth/callback
CLOSEGATE_SESSION_SECRET=<32-byte-random-string>
```

### Per-IdP wiring guides

Full step-by-step setup for each IdP — including app-registration screenshots, redirect-URI patterns, and group-claim mapping:

| IdP | Guide |
|---|---|
| **Microsoft Entra ID (Azure AD)** | [docs.esploro.group/closegate/integrations/sso-entra-id/](https://docs.esploro.group/closegate/integrations/sso-entra-id/) |
| **Okta** | [docs.esploro.group/closegate/integrations/sso-okta/](https://docs.esploro.group/closegate/integrations/sso-okta/) |
| **Google Workspace** | [docs.esploro.group/closegate/integrations/sso-google-workspace/](https://docs.esploro.group/closegate/integrations/sso-google-workspace/) |
| **Cloudflare Access** | [docs.esploro.group/closegate/integrations/sso-cloudflare-access/](https://docs.esploro.group/closegate/integrations/sso-cloudflare-access/) |
| **SAML 2.0 (any provider, via oauth2-proxy)** | [docs.esploro.group/closegate/integrations/sso-saml-via-oauth2-proxy/](https://docs.esploro.group/closegate/integrations/sso-saml-via-oauth2-proxy/) |

## Per-actor identity → server-side SoD

Every authenticated request resolves to an `Actor`:

```python
Actor(id="human:alice@example.com", kind="human")
Actor(id="llm:sess-abc123",         kind="llm")     # LLM-driven turn
Actor(id="engine:autoconfirm",      kind="engine")  # background worker
```

The actor is set as the `X-Actor-Id` header on every outgoing MCP call to `closegate-engine`. The policy gate enforces:

- **Segregation of Duties (SoD)** — proposer ≠ confirmer, server-side, regardless of what the LLM tries to send
- **Source vs actor mismatch** — `source=llm` with `actor.kind=human` is denied (defense-in-depth against LLM impersonating a human)
- **No `actor_id` parameter** — MCP tools never accept an actor id as a tool argument. Identity is bound to the transport.

## HITL approval inbox — Block Kit + Adaptive Card deeplink-back

When the policy gate routes a state-changing action to HITL, `closegate-agent` writes an `escalation` record. The web workspace UI renders it; Slack and Microsoft Teams notifiers deeplink back to the canonical web record via Block Kit (Slack) and Adaptive Card 1.5 (Teams). Resolution flows through the gate again (SoD enforced on the approver).

```http
GET  /api/inbox/escalations?status=pending&assignee=alice@example.com
POST /api/inbox/escalations/{id}/resolve
     { "action": "confirm" | "reject" | "withdraw", "rationale": "..." }
```

## Configuration

| Environment variable | Default | Purpose |
|---|---|---|
| `CLOSEGATE_AGENT_PORT` | `8000` | HTTP port |
| `CLOSEGATE_AGENT_DB_PATH` | `./data/agent.db` | SQLite agent-session store |
| `CLOSEGATE_ENGINE_MCP_URL` | `http://127.0.0.1:8001/mcp` | URL of the engine MCP server |
| `CLOSEGATE_LIVE_LLM` | `0` | `1` calls Claude; `0` runs canned responses (demo/test) |
| `ANTHROPIC_API_KEY` | — | Required when `CLOSEGATE_LIVE_LLM=1` |
| `CLOSEGATE_AGENT_MODEL` | — | Claude model ID, e.g. `claude-sonnet-4-6`. Pin in production. |
| `CLOSEGATE_AUTH_BACKEND` | `header-trust` | `header-trust` or `oidc` |
| `CLOSEGATE_OIDC_*` | — | OIDC issuer / client id / secret / redirect uri |
| `CLOSEGATE_SESSION_SECRET` | — | 32-byte secret for signed session cookies |

## Frequently asked questions

### What is `closegate-agent`?

`closegate-agent` is an **open-source FastAPI agent loop** with built-in HITL approval inbox, segregation-of-duties enforcement, and enterprise SSO (Entra ID / Okta / Google Workspace / Cloudflare Access / SAML via oauth2-proxy). It wraps the [closegate-engine](https://pypi.org/project/closegate-engine/) MCP server with a REST API suitable for a web workspace or a mobile-responsive approval UI.

### Do I have to use Claude / the Anthropic SDK?

No. The default loop uses the [Claude Agent SDK](https://docs.anthropic.com/en/api/agent-sdk-python) for convenience, but the [closegate-engine](https://pypi.org/project/closegate-engine/) MCP server it talks to is LLM-agnostic. You can fork the agent loop, swap in OpenAI, Gemini, or open-weight models, and keep the rest of the stack (HITL inbox, SSO, audit log) unchanged.

### Which SSO / IdP providers are supported?

**Native OIDC**: Microsoft Entra ID (Azure AD), Okta, Auth0, Google Workspace, Microsoft 365, any OIDC-compliant provider. **Reverse-proxy header-trust**: Cloudflare Access, oauth2-proxy, Pomerium, AWS ALB with IAM auth, plus SAML 2.0 via oauth2-proxy in front. See the per-IdP wiring guides above.

### Where does the agent state live?

In `agent.db` — a SQLite database separate from the engine's `recon.db`. Two databases by design: `recon.db` is the SOX-relevant book of record (append-only audit log with `BEFORE UPDATE`/`BEFORE DELETE` triggers); `agent.db` is orchestration metadata (sessions, chat turns, traces, pending approvals). The agent service has no Python import path into the engine — every state-changing call goes through MCP HTTP with `X-Actor-Id` bound to the transport.

### Can I use this without `closegate-engine`?

Not meaningfully. `closegate-agent` is the FastAPI + auth + HITL layer that sits in front of `closegate-engine`'s MCP server. If you only want the policy gate primitive (no FastAPI, no agent loop, no MCP), install [`closegate-policy`](https://pypi.org/project/closegate-policy/) directly.

### Is this production-ready?

**Status: alpha.** 986 passing tests across the workspace, 29 OIDC + auth-middleware tests in this package alone. Pre-1.0 means breaking changes are possible at minor bumps — [pin tight](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md#versioning-policy-pre-10) (`closegate-agent==0.1.0`) until 1.0. Don't point at real financial data without the [SECURITY.md go-live checklist](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#running-closegate-against-real-data).

## Related packages

| Package | Role |
|---|---|
| [`closegate-policy`](https://pypi.org/project/closegate-policy/) | The standalone policy gate primitive. No MCP, no Docker, no FastAPI — pure Python. |
| [`closegate-engine`](https://pypi.org/project/closegate-engine/) | MCP server + reconciliation engine + AP 3-way matcher. Drops into Claude Desktop / Cursor / OpenAI Apps SDK. |
| **[`closegate-agent`](https://pypi.org/project/closegate-agent/)** | FastAPI agent loop + HITL inbox + OIDC SSO (this package). |
| [`closegate`](https://pypi.org/project/closegate/) | Umbrella metapackage — installs all three siblings together. |

## Links

- **Documentation** — [docs.esploro.group/closegate/](https://docs.esploro.group/closegate/)
- **Source** — [github.com/esploro-group/closegate](https://github.com/esploro-group/closegate)
- **Docker image** — `ghcr.io/esploro-group/closegate-agent:0.1.0`
- **Changelog** — [CHANGELOG.md](https://github.com/esploro-group/closegate/blob/main/CHANGELOG.md)
- **Security** — [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)

License: **Apache-2.0**.

## Part of Esploro

`closegate` is built by **[Esploro](https://www.esploro.group)**, which does evidence-first investment research and open-sources the tools it builds to do it.

| Project | Description |
| --- | --- |
| [sigc](https://github.com/esploro-group/sigc) | The quant's compiler: write an alpha idea once, then backtest it and run it in production. |
| [bondfoundry](https://github.com/esploro-group/bondfoundry) | AI assistant for the buy-side fixed-income desk; reference implementation of FINOS AIGF v2.0. |
