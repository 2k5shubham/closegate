---
title: closegate SSO with SAML 2.0 via oauth2-proxy
description: Wire closegate to a SAML 2.0 IdP using oauth2-proxy as a reverse-proxy translator. Suitable for ADFS, Shibboleth, PingFederate, OneLogin SAML, and enterprise procurement teams that require SAML.
schema_type: HowTo
---

# closegate SSO with SAML 2.0 via oauth2-proxy

<div class="answer-box" markdown>
**closegate's native OIDC backend doesn't speak SAML 2.0 directly** —
maintaining a SAML library is genuinely painful (XML signing, metadata
quirks, per-IdP extensions). The clean path: put **oauth2-proxy** in
front of closegate, configure it to talk SAML to your IdP, and let it
inject an `X-Auth-Request-Email` header that closegate's existing
`HeaderTrustBackend` reads. The proxy owns the SAML protocol; closegate
stays auth-protocol-agnostic.
</div>

## When to use this path

- Your IdP only speaks SAML 2.0 (older ADFS, Shibboleth, PingFederate
  Classic).
- Your enterprise procurement / vendor-onboarding requires SAML.
- You're in a US government / regulated environment where OIDC tokens
  aren't approved.

For modern IdPs that support OIDC (Entra ID, Okta, Auth0, Google
Workspace), prefer the [native OIDC path](sso-entra-id.md) — it's
fewer moving parts.

## Architecture

```text
browser ──► nginx / Caddy / Traefik ──► oauth2-proxy ──► closegate-web + closegate-agent
                  │                          │
                  │                          ├── SAML 2.0 ──► your IdP
                  │
                  └── HTTPS termination
```

oauth2-proxy authenticates the user via SAML, then injects authenticated
headers (`X-Auth-Request-Email`, `X-Auth-Request-User`) into the upstream
request before it reaches closegate. closegate's `HeaderTrustBackend`
reads `X-Actor-Id` — we configure oauth2-proxy to rename the header.

## Step 1 — deploy oauth2-proxy

The `docker-compose.proxy.yml` overlay in the closegate repo adds it as
a service:

```bash
docker compose -f docker-compose.yml -f docker-compose.proxy.yml up
```

The overlay maps:

- Port 4180 (oauth2-proxy) → publicly exposed (e.g. behind your load balancer)
- closegate-web + closegate-agent → only reachable via the proxy

## Step 2 — configure oauth2-proxy for SAML

oauth2-proxy speaks OIDC natively, so the cleanest pattern is to use a
**SAML-to-OIDC translator** in front of your IdP. Three good options:

- **Keycloak** — free, self-hosted, exposes both SAML and OIDC.
  Configure your IdP as a SAML federated identity provider in Keycloak;
  point oauth2-proxy at Keycloak's OIDC.
- **Pomerium** — commercial; one product handles both protocols.
- **dex** — small open-source IdP; SAML connector ships in the main repo.

Once your translator is up, the oauth2-proxy config looks like:

```yaml
# oauth2-proxy.yaml
provider: oidc
oidc_issuer_url: https://keycloak.yourcompany.com/realms/closegate
client_id: closegate-proxy
client_secret: <secret>
redirect_url: https://closegate.yourcompany.com/oauth2/callback
cookie_secret: <random 32 bytes base64>
upstreams:
  - http://closegate-web:5173/
  - http://closegate-agent:8000/api/
email_domains:
  - yourcompany.com
set_xauthrequest: true        # injects X-Auth-Request-Email
pass_user_headers: true
pass_access_token: false
```

## Step 3 — map oauth2-proxy header → closegate actor_id

closegate's `HeaderTrustBackend` reads `X-Actor-Id` by default. Two ways
to wire oauth2-proxy's `X-Auth-Request-Email` into it:

**Option A: rename via reverse-proxy header rewrite**

In your nginx / Caddy / Traefik config between oauth2-proxy and
closegate:

```nginx
# nginx
proxy_set_header X-Actor-Id "human:saml:$http_x_auth_request_email";
```

**Option B: configure closegate's HeaderTrustBackend to read X-Auth-Request-Email**

In your closegate env:

```bash
CLOSEGATE_AUTH_BACKEND=header-trust
CLOSEGATE_HEADER_TRUST_HEADER=x-auth-request-email
```

Option B is simpler if you don't already operate the intermediate nginx.

> **Note:** the `human:` prefix matters — closegate's SoD model uses
> the prefix to classify actors as human / llm / engine. With option B,
> `HeaderTrustBackend` accepts a bare email and you lose the prefix.
> Option A preserves the prefix.

## Step 4 — sanity-test

1. Open `https://closegate.yourcompany.com/` in an incognito window.
2. nginx routes to oauth2-proxy. oauth2-proxy sees no session →
   redirects to Keycloak (or your translator).
3. Keycloak federates to your SAML IdP → user signs in there.
4. SAML assertion comes back to Keycloak → Keycloak issues OIDC token to
   oauth2-proxy.
5. oauth2-proxy sets its session cookie + redirects to the original URL.
6. Subsequent requests carry `X-Auth-Request-Email` → closegate's gate
   sees the user's identity.

## What you give up vs native OIDC

- **One more moving part** — Keycloak (or equivalent translator).
- **Logout requires SAML SLO** — single-logout coordination across IdP,
  Keycloak, oauth2-proxy, and closegate. Each tier has its own session.
  Easiest: short cookie TTLs (1h) so users re-authenticate frequently.
- **`actor_id` is whatever the email field carries** — no group claims,
  no `sub`, just an email string.

## Common pitfalls

| Symptom | Likely cause |
|---|---|
| oauth2-proxy login works, closegate still 401s | Header name mismatch. Confirm `CLOSEGATE_HEADER_TRUST_HEADER` or the nginx rewrite. |
| `human:saml:` prefix missing in audit log | Option B above. Switch to A, or extend `HeaderTrustBackend` to prepend the prefix. |
| User signs out of closegate but is still signed in elsewhere | SAML SLO not wired. Implement per-IdP, or accept short TTLs. |
| oauth2-proxy errors with `Failed to validate token` | The OIDC issuer URL in oauth2-proxy doesn't match what Keycloak issued. Double-check the realm name. |

## Related

- [closegate SSO via Cloudflare Access](sso-cloudflare-access.md) — easier alternative if you're already on Cloudflare
- [Native OIDC (Entra)](sso-entra-id.md)
- [Native OIDC (Okta)](sso-okta.md)
- Upstream: [oauth2-proxy docs](https://oauth2-proxy.github.io/oauth2-proxy/)
- Upstream: [Keycloak SAML federation](https://www.keycloak.org/docs/latest/server_admin/#_saml)
