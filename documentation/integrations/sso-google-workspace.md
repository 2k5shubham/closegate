---
title: closegate SSO with Google Workspace
description: Step-by-step guide to wire closegate's native OIDC backend to Google Workspace via Google Cloud OAuth 2.0 credentials. Covers OAuth client setup, redirect URI, scopes, and claim mapping.
schema_type: HowTo
---

# closegate SSO with Google Workspace

<div class="answer-box" markdown>
**Wire closegate to Google Workspace** by creating an OAuth 2.0 client in
Google Cloud Console (any Cloud project will do — even a free one), copying
the issuer / client_id / client_secret into closegate's env, and setting
`CLOSEGATE_AUTH_BACKEND=oidc`. The `hd` claim restricts logins to your
Workspace domain so external users can't authenticate even if they have a
Google account. End-to-end setup is ~10 minutes.
</div>

## Prereqs

- Google Workspace admin (for domain-restricted login) and a Google Cloud
  project (any free-tier project works).
- A deployed closegate.
- The closegate web URL — e.g. `https://closegate.yourcompany.com`.

## Step 1 — create the OAuth client in Google Cloud

[console.cloud.google.com](https://console.cloud.google.com) → select or
create a project → **APIs & Services** → **Credentials** →
**Create credentials** → **OAuth client ID**:

| Field | Value |
|---|---|
| **Application type** | **Web application** |
| **Name** | `closegate` |
| **Authorized JavaScript origins** | `https://closegate.yourcompany.com` |
| **Authorized redirect URIs** | `https://closegate.yourcompany.com/api/auth/callback` |

Save. Note the **Client ID** and **Client secret** shown in the modal.

If this is the project's first OAuth client, Google asks you to configure
the **OAuth consent screen** first. Pick:

- **User type**: **Internal** if you only want your Workspace domain to
  sign in (recommended). External + Verified if you're a hosted SaaS.
- **App name**: closegate
- **User support email**: your admin email
- **Authorized domains**: `yourcompany.com`

Internal type skips the verification process and restricts logins to
your Workspace domain by default.

## Step 2 — set closegate env vars

Add to your `.env`:

```bash
CLOSEGATE_AUTH_BACKEND=oidc

# Google's OIDC issuer is fixed — same for every Workspace tenant.
CLOSEGATE_OIDC_ISSUER=https://accounts.google.com

CLOSEGATE_OIDC_CLIENT_ID=<CLIENT_ID_FROM_STEP_1>.apps.googleusercontent.com
CLOSEGATE_OIDC_CLIENT_SECRET=<CLIENT_SECRET_FROM_STEP_1>
CLOSEGATE_OIDC_REDIRECT_URI=https://closegate.yourcompany.com/api/auth/callback
CLOSEGATE_OIDC_SCOPES=openid profile email
CLOSEGATE_OIDC_ACTOR_CLAIM=email

# Generate: python -c "import secrets; print(secrets.token_hex(32))"
CLOSEGATE_SESSION_SECRET=<RANDOM_HEX_64>

CLOSEGATE_ENV=prod
```

Restart:

```bash
docker compose restart agent
```

## Step 3 — sanity-test

1. Open `https://closegate.yourcompany.com/` in an incognito window.
2. Middleware redirects → `/api/auth/login` → Google account chooser.
3. Sign in with a Workspace user. Internal-type OAuth apps skip the
   external-app consent screen.
4. Google redirects to `/api/auth/callback`. closegate validates and
   sets the session cookie.
5. Workspace header shows the user's Google display name.

## Step 4 — restrict to your domain (defense in depth)

Google issues OIDC tokens with an `hd` claim (Hosted Domain) when the
user is in a Workspace tenant. closegate doesn't enforce this today,
but you can add a custom check by extending `OIDCBackend.claims_to_result()`
to refuse non-Workspace tokens:

```python
# packages/closegate_agent/src/closegate_agent/auth/oidc.py
def _claims_to_result(self, claims):
    if claims.get("hd") != "yourcompany.com":
        raise AuthError("only Workspace-domain users may sign in")
    return super()._claims_to_result(claims)
```

For most deployments, the **Internal** OAuth consent screen type already
enforces this server-side — Google refuses to issue tokens to non-domain
users before they even reach closegate.

## Common pitfalls

| Symptom | Likely cause |
|---|---|
| `redirect_uri_mismatch` from Google | Step 1's "Authorized redirect URIs" doesn't match `CLOSEGATE_OIDC_REDIRECT_URI` byte-identical. |
| Personal `@gmail.com` users can sign in | OAuth consent screen is set to **External**. Change to **Internal** for Workspace-only. |
| `actor_id` is the Google numeric user-id | Default `actor_claim` is `sub` (numeric). Set `CLOSEGATE_OIDC_ACTOR_CLAIM=email`. |
| Token doesn't include `email` claim | The `email` scope wasn't requested. Confirm `CLOSEGATE_OIDC_SCOPES=openid profile email`. |
| Workspace user from another tenant can sign in | OAuth screen is External + Verified. Add `hd` claim check (above) or switch to Internal. |

## Production checklist

- [ ] OAuth consent screen set to **Internal** (Workspace-only)
- [ ] Authorized redirect URI matches `CLOSEGATE_OIDC_REDIRECT_URI`
- [ ] `CLOSEGATE_SESSION_SECRET` set, 64-char hex
- [ ] `CLOSEGATE_ENV=prod` set
- [ ] `CLOSEGATE_OIDC_REDIRECT_URI` uses HTTPS
- [ ] Audit-log entries show `human:oidc:<email>` format

## Related

- [closegate SSO with Microsoft Entra ID](sso-entra-id.md)
- [closegate SSO with Okta](sso-okta.md)
- [closegate SSO via Cloudflare Access](sso-cloudflare-access.md)
- Upstream: [Google OAuth 2.0 OIDC reference](https://developers.google.com/identity/openid-connect/openid-connect)
