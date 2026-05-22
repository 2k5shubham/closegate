---
title: closegate SSO with Microsoft Entra ID (formerly Azure AD)
description: Step-by-step guide to wire closegate's native OIDC backend to Microsoft Entra ID. Covers app registration, redirect URI, claim mapping, and a sanity-test login flow.
schema_type: HowTo
---

# closegate SSO with Microsoft Entra ID

<div class="answer-box" markdown>
**Wire closegate to Microsoft Entra ID** (formerly Azure AD, the SSO that
backs every Microsoft 365 tenant) by registering closegate as an OIDC
application in Entra, copying the issuer / client_id / client_secret into
closegate's env, and setting `CLOSEGATE_AUTH_BACKEND=oidc`. Works for
Entra ID tenants, Entra External ID (B2C), and the legacy Azure AD v2.0
endpoint. End-to-end setup is ~15 minutes for a tenant admin.
</div>

## Prereqs

- Tenant admin or app developer role in your Entra ID tenant.
- A deployed closegate (docker-compose, fly.io, or self-hosted Kubernetes).
- The closegate web URL — e.g. `https://closegate.yourcompany.com`.

## Step 1 — register the app in Entra

In the Azure portal → **Microsoft Entra ID** → **App registrations** →
**New registration**:

| Field | Value |
|---|---|
| **Name** | `closegate` (or `closegate-prod` / `closegate-staging` for multiple envs) |
| **Supported account types** | "Accounts in this organizational directory only" (single-tenant). Multi-tenant if you're an MSP or hosting closegate across orgs. |
| **Redirect URI** | Platform: **Web**. URL: `https://closegate.yourcompany.com/api/auth/callback` |

After creation, note:

- **Application (client) ID** → `CLOSEGATE_OIDC_CLIENT_ID`
- **Directory (tenant) ID** → goes into the issuer URL below

## Step 2 — generate a client secret

In the new app → **Certificates & secrets** → **New client secret**.

- **Description**: `closegate-prod-2026` (rotate annually)
- **Expires**: 12 months (Microsoft caps at 24 max)

Copy the **Value** (not the Secret ID) immediately — it's only shown once.
This goes into `CLOSEGATE_OIDC_CLIENT_SECRET`.

## Step 3 — wire claims

In the app → **Token configuration** → **Add optional claim**:

| Token type | Claims to add |
|---|---|
| ID token | `email`, `preferred_username`, `upn`, `name` |
| Access token | `email` (if API calls will check it) |

Why: Entra's default ID token includes `sub`, `oid`, `tid`, and audience
claims. closegate's default actor_claim is `sub`, but most operators
prefer `email` for human-readable audit-log identity. Set
`CLOSEGATE_OIDC_ACTOR_CLAIM=email` in the closegate env to use email as
the `actor_id` source.

## Step 4 — set closegate env vars

Add to your `.env` (or `docker compose` env, or fly secrets):

```bash
CLOSEGATE_AUTH_BACKEND=oidc

# Entra issuer URL — use the tenant ID from step 1.
# v2.0 endpoint is mandatory for OIDC. Don't use the v1.0 (login.microsoftonline.com/{tenant}/oauth2).
CLOSEGATE_OIDC_ISSUER=https://login.microsoftonline.com/<TENANT_ID>/v2.0

CLOSEGATE_OIDC_CLIENT_ID=<APPLICATION_CLIENT_ID>
CLOSEGATE_OIDC_CLIENT_SECRET=<VALUE_FROM_STEP_2>
CLOSEGATE_OIDC_REDIRECT_URI=https://closegate.yourcompany.com/api/auth/callback
CLOSEGATE_OIDC_SCOPES=openid profile email
CLOSEGATE_OIDC_ACTOR_CLAIM=email

# Generate with: python -c "import secrets; print(secrets.token_hex(32))"
# Rotate to log everyone out.
CLOSEGATE_SESSION_SECRET=<RANDOM_HEX_64>

CLOSEGATE_ENV=prod
```

Restart the agent service:

```bash
docker compose restart agent
# or, for the consolidated image
docker compose restart
```

## Step 5 — sanity-test the login flow

1. Open `https://closegate.yourcompany.com/` in a private browser window.
2. The agent's middleware detects no session → redirects to
   `/api/auth/login` → redirects to Entra.
3. Sign in with a tenant user. Entra prompts for consent on the first
   sign-in (admins can grant tenant-wide consent in the app registration
   under **API permissions** → **Grant admin consent**).
4. Entra redirects to `/api/auth/callback`. closegate validates the ID
   token, sets the session cookie, redirects to `/`.
5. The workspace header now shows the user's display name in the top
   right. Click it → "Sign out" clears the closegate session cookie.

## Step 6 — audit-log verification

Every action the user takes now records `actor_id=human:oidc:<email>`
in the `audit_events` table. Verify via:

```sql
SELECT actor_id, event_type, ts FROM audit_events ORDER BY id DESC LIMIT 10;
```

If you see `human:demo-user` in newly-written rows, the OIDC flow isn't
taking effect — confirm the env var values and check the agent logs.

## Common pitfalls

| Symptom | Likely cause |
|---|---|
| Redirect to Entra works, callback errors with `invalid_client` | Client secret mismatch. Regenerate. |
| Callback errors with `AADSTS50011: redirect URI mismatch` | The redirect URI in step 1 doesn't match `CLOSEGATE_OIDC_REDIRECT_URI`. They must be byte-identical (trailing slash counts). |
| Login works but `actor_id` is `human:oidc:<long-guid>` | Default `actor_claim` is `sub` (Entra's per-user GUID). Set `CLOSEGATE_OIDC_ACTOR_CLAIM=email` for human-readable. |
| Repeated re-login after every page load | `CLOSEGATE_SESSION_SECRET` is changing between requests (e.g. different containers reading different env). Make it persistent + identical across all agent replicas. |
| `AADSTS65001: User has not consented` | Admin needs to grant consent in **API permissions** → **Grant admin consent for your-org**. |

## Production checklist

- [ ] Tenant admin granted consent (not per-user)
- [ ] Client secret expires more than 90 days from now
- [ ] `CLOSEGATE_SESSION_SECRET` is a true random 64-char hex (not a guessable string)
- [ ] `CLOSEGATE_ENV=prod` (so the dev banner is hidden and Secure cookies are required)
- [ ] `CLOSEGATE_OIDC_REDIRECT_URI` uses HTTPS
- [ ] Tenant-restricted (single-tenant) unless the deployment is explicitly multi-tenant
- [ ] [Audit log retention](../concepts/audit-trail.md) tested and a sample query exported

## Related

- [closegate SSO with Okta](sso-okta.md)
- [closegate SSO with Google Workspace](sso-google-workspace.md)
- [closegate SSO via Cloudflare Access](sso-cloudflare-access.md)
- [SAML via oauth2-proxy](sso-saml-via-oauth2-proxy.md)
- Upstream: [Entra ID OIDC reference](https://learn.microsoft.com/entra/identity-platform/v2-protocols-oidc)
