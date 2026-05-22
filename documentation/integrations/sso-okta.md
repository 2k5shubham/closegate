---
title: closegate SSO with Okta
description: Step-by-step guide to wire closegate's native OIDC backend to Okta. Covers OIDC application creation, redirect URI, scopes, claim mapping, and a sanity-test login flow.
schema_type: HowTo
---

# closegate SSO with Okta

<div class="answer-box" markdown>
**Wire closegate to Okta** by creating an OIDC web application in the Okta
admin console, copying issuer / client_id / client_secret into closegate's
env, and setting `CLOSEGATE_AUTH_BACKEND=oidc`. Works for Okta Workforce
Identity, Auth0 (now Okta CIC), and Okta-managed B2B tenants. End-to-end
setup is ~10 minutes for an Okta admin.
</div>

## Prereqs

- Okta admin role.
- A deployed closegate (docker-compose, fly.io, or self-hosted Kubernetes).
- The closegate web URL — e.g. `https://closegate.yourcompany.com`.

## Step 1 — create the OIDC application in Okta

Okta Admin Console → **Applications** → **Applications** →
**Create App Integration**:

| Field | Value |
|---|---|
| **Sign-in method** | **OIDC — OpenID Connect** |
| **Application type** | **Web Application** |

Then:

| Field | Value |
|---|---|
| **App integration name** | `closegate` |
| **Grant type** | Authorization Code |
| **Sign-in redirect URIs** | `https://closegate.yourcompany.com/api/auth/callback` |
| **Sign-out redirect URIs** | `https://closegate.yourcompany.com/` |
| **Controlled access** | Allow everyone in your org (or restrict to a group) |

Save. Note the **Client ID** and **Client secret** shown on the next
screen — these become `CLOSEGATE_OIDC_CLIENT_ID` and
`CLOSEGATE_OIDC_CLIENT_SECRET`.

## Step 2 — choose your authorization server

Okta has two issuer styles:

- **Default authorization server** — `https://<your-org>.okta.com/oauth2/default`
  (every Okta tenant has one). Easiest.
- **Custom authorization server** — `https://<your-org>.okta.com/oauth2/<auth_server_id>`
  if you've created one for API scoping.

For closegate, the default is fine unless your org has policies that
restrict it.

## Step 3 — wire claims (optional but recommended)

The default Okta ID token includes `sub`, `name`, `email`, `email_verified`.
If you want a stricter claim set or to add group memberships:

Okta Admin Console → **Security** → **API** → your auth server →
**Claims** → **Add Claim**:

- **Name**: `groups`
- **Include in token type**: ID Token, Always
- **Value type**: Groups
- **Filter**: Matches regex `.*` (or whatever scope you want)

For most closegate deployments, `email` is the right `actor_claim`. Set
`CLOSEGATE_OIDC_ACTOR_CLAIM=email` so audit-log entries show human-readable
identities.

## Step 4 — set closegate env vars

Add to your `.env`:

```bash
CLOSEGATE_AUTH_BACKEND=oidc

# Okta issuer — replace <your-org> with your tenant.
# `/oauth2/default` is the standard auth-server suffix.
CLOSEGATE_OIDC_ISSUER=https://<your-org>.okta.com/oauth2/default

CLOSEGATE_OIDC_CLIENT_ID=<CLIENT_ID_FROM_STEP_1>
CLOSEGATE_OIDC_CLIENT_SECRET=<CLIENT_SECRET_FROM_STEP_1>
CLOSEGATE_OIDC_REDIRECT_URI=https://closegate.yourcompany.com/api/auth/callback
CLOSEGATE_OIDC_SCOPES=openid profile email
CLOSEGATE_OIDC_ACTOR_CLAIM=email

# Generate: python -c "import secrets; print(secrets.token_hex(32))"
CLOSEGATE_SESSION_SECRET=<RANDOM_HEX_64>

CLOSEGATE_ENV=prod
```

Restart the agent service:

```bash
docker compose restart agent
```

## Step 5 — sanity-test the login flow

1. Open `https://closegate.yourcompany.com/` in an incognito window.
2. Middleware redirects → `/api/auth/login` → Okta.
3. Sign in. Okta prompts for consent on first sign-in if the app is
   user-consent-based (default for new apps).
4. Okta redirects to `/api/auth/callback`. closegate validates the ID
   token and sets the session cookie.
5. Workspace header shows the user's display name in the top right.

## Step 6 — Auth0 (Okta CIC) specifics

If you're using Auth0 (the Okta CIC product) rather than Okta Workforce:

- Issuer is `https://<your-tenant>.us.auth0.com/` or
  `https://<your-tenant>.eu.auth0.com/` (note the trailing slash — Auth0
  is strict).
- "Application Type" is **Regular Web Application**.
- Allowed callback URLs and Allowed logout URLs go in **Settings**.
- Scopes include `openid profile email` by default.

## Common pitfalls

| Symptom | Likely cause |
|---|---|
| `invalid_redirect_uri` from Okta | Trailing slash mismatch. Okta is strict; `https://app.com/api/auth/callback` ≠ `https://app.com/api/auth/callback/`. |
| `401 invalid_token_signature` in closegate logs | The issuer URL doesn't match the actual JWKS. Confirm `/oauth2/default` (or whichever auth server you picked) is correct. |
| `actor_id` shows Okta UUID instead of email | Default `actor_claim` is `sub`. Set `CLOSEGATE_OIDC_ACTOR_CLAIM=email`. |
| First sign-in works, subsequent fails | Cookie domain mismatch. The agent + web must be on the same domain (or the agent must accept cross-origin cookies with `credentials: include`). |
| Token includes `groups` claim but closegate ignores it | closegate uses claims for `actor_id` only. Group-based authorization is on the v1.x roadmap; today, gate SoD relies on per-actor identity. |

## Production checklist

- [ ] Okta auth-server policies allow the closegate app
- [ ] Client secret expires more than 90 days from now
- [ ] `CLOSEGATE_SESSION_SECRET` is a true random 64-char hex
- [ ] `CLOSEGATE_ENV=prod` set
- [ ] `CLOSEGATE_OIDC_REDIRECT_URI` uses HTTPS
- [ ] App's Sign-in redirect URI matches `CLOSEGATE_OIDC_REDIRECT_URI` byte-identical
- [ ] Audit-log retention tested

## Related

- [closegate SSO with Microsoft Entra ID](sso-entra-id.md)
- [closegate SSO with Google Workspace](sso-google-workspace.md)
- [closegate SSO via Cloudflare Access](sso-cloudflare-access.md)
- Upstream: [Okta OIDC reference](https://developer.okta.com/docs/concepts/oauth-openid/)
