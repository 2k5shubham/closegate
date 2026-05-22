---
title: closegate SSO via Cloudflare Access
description: Wire closegate to Cloudflare Access — a zero-trust reverse proxy that handles OIDC, SAML, and mTLS in one product. Easiest path if your DNS is already on Cloudflare.
schema_type: HowTo
---

# closegate SSO via Cloudflare Access

<div class="answer-box" markdown>
**Cloudflare Access is the lowest-friction SSO path for closegate.** It
sits in front of your deployment, handles the OIDC / SAML / mTLS dance
against any of 20+ IdPs (including Entra ID, Okta, Google Workspace,
GitHub, and Azure AD B2C), and injects a `Cf-Access-Authenticated-User-Email`
header that closegate's `HeaderTrustBackend` reads. Works for any
closegate deployment whose DNS is on Cloudflare — ~10 minutes to wire,
$0 for up to 50 users on the Cloudflare Zero Trust free tier.
</div>

## When this is the right path

- Your DNS is already on Cloudflare.
- You want SAML or OIDC without running auth-protocol code yourself.
- You're under 50 users (free tier) or willing to pay the Zero Trust
  per-seat fee.
- You want IP allowlists, device posture checks, or country-block
  policies layered on top of SSO (Cloudflare handles all of these
  natively).

## Step 1 — set up Cloudflare Zero Trust

1. [one.dash.cloudflare.com](https://one.dash.cloudflare.com) → create
   your Zero Trust org if you haven't.
2. **Settings** → **Authentication** → **Login methods** → **Add**.
   Pick your IdP (Entra, Okta, GitHub, Google, etc.) and follow the
   per-IdP wizard.

## Step 2 — create an Access application for closegate

**Access** → **Applications** → **Add an application** → **Self-hosted**:

| Field | Value |
|---|---|
| **Application name** | closegate |
| **Subdomain** | `closegate` |
| **Domain** | `yourcompany.com` |
| **Path** | (empty — protects everything) |
| **Application Domain** | `https://closegate.yourcompany.com` |
| **Session duration** | 24h (or your org's policy) |

Click **Next**.

### Add policies

Create at least one **Allow** policy:

| Field | Value |
|---|---|
| **Policy name** | Allow finance team |
| **Action** | Allow |
| **Configure rules** | Include: **Emails ending in** `@yourcompany.com` |

Optionally add a **Require** rule — Cloudflare device posture (managed
laptops only), country (US/CA only), corporate IP CIDR, etc.

## Step 3 — set closegate env vars

```bash
# Use the existing reverse-proxy backend; Cloudflare Access is the proxy.
CLOSEGATE_AUTH_BACKEND=header-trust

# Cloudflare Access sets `Cf-Access-Authenticated-User-Email`. Tell
# closegate to read that header instead of the default X-Actor-Id.
CLOSEGATE_HEADER_TRUST_HEADER=cf-access-authenticated-user-email

# Generate a session secret even though Access cookies are handled
# upstream — closegate's own session module needs one. Random hex 64.
CLOSEGATE_SESSION_SECRET=<RANDOM_HEX_64>

CLOSEGATE_ENV=prod
```

Restart:

```bash
docker compose restart agent
```

## Step 4 — point DNS at Cloudflare

If closegate isn't already behind Cloudflare:

1. In your DNS provider, add an **A** / **AAAA** / **CNAME** record for
   `closegate.yourcompany.com` pointing at your deployment.
2. In Cloudflare → **DNS** → set the record to **Proxied** (orange cloud).
3. Cloudflare now sits between users and closegate.

For Argo Tunnel / Cloudflare Tunnel users, point the tunnel at the
agent service's internal port.

## Step 5 — sanity-test

1. Open `https://closegate.yourcompany.com/` in an incognito window.
2. Cloudflare Access intercepts → identity provider chooser → IdP login.
3. After successful auth, Cloudflare sets its session cookie + injects
   `Cf-Access-Authenticated-User-Email: alice@yourcompany.com` into the
   upstream request.
4. closegate's `HeaderTrustBackend` reads the header → `actor_id` =
   `human:alice@yourcompany.com`.
5. Workspace header shows the user's identity.

## What you get for free

Cloudflare Access bundles in features that would be separate code in
closegate:

- **Device posture checks** — only Microsoft Intune-managed devices,
  only macOS, only Chrome OS, etc.
- **WARP / Tunnel** — keep closegate off the public internet entirely;
  Access tunnel terminates inside your VPC.
- **Country / IP / ASN policies** — block known-VPN ranges, restrict to
  corporate offices.
- **mTLS** — require a client certificate as a second factor.
- **Logs** — every access decision in Cloudflare's audit log; exportable
  to your SIEM.

## What you give up

- **Vendor lock-in** to Cloudflare for SSO. Migrating to another
  reverse proxy means re-wiring the proxy layer.
- **One more bill** above the free-tier 50-user limit ($3/user/month
  as of 2026-Q1).
- **Email-only identity** — `actor_id` is the user's email; if you want
  group claims, set up a Cloudflare Access Service Token + your own
  group-resolution endpoint.

## Common pitfalls

| Symptom | Likely cause |
|---|---|
| closegate sees no `Cf-Access-*` headers | DNS isn't Proxied (orange cloud). Confirm in Cloudflare DNS panel. |
| 403 from Cloudflare on every request | No Allow policy matched. Open Access logs in Cloudflare → see refused reason. |
| Login loop — auth works, closegate redirects to login | `CLOSEGATE_HEADER_TRUST_HEADER` typo. Cloudflare's header is `Cf-Access-Authenticated-User-Email` (lowercase in HTTP/2). |
| `actor_id` is the email but `human:` prefix missing | `HeaderTrustBackend` doesn't auto-prefix when the header doesn't carry one. Either accept the bare email or extend the backend to prepend `human:cfaccess:`. |
| Cloudflare TLS error 1003 | DNS proxied but origin server doesn't have a cert. Use Cloudflare's "Flexible" SSL or set up a real cert at the origin. |

## Production checklist

- [ ] At least one Allow policy on the Access app
- [ ] Session duration ≤ 24h
- [ ] Cloudflare DNS record is Proxied
- [ ] `CLOSEGATE_ENV=prod`, dev banner hidden
- [ ] `closegate.yourcompany.com` only reachable through Cloudflare
- [ ] Audit log entries show `human:<email>` actor format
- [ ] Cloudflare Access audit logs exported to your SIEM

## Related

- [closegate SSO with Microsoft Entra ID](sso-entra-id.md)
- [closegate SSO with Okta](sso-okta.md)
- [closegate SSO with Google Workspace](sso-google-workspace.md)
- [SAML via oauth2-proxy](sso-saml-via-oauth2-proxy.md)
- Upstream: [Cloudflare Access docs](https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-apps/)
