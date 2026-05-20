# Deployment files

This directory holds production-shape deployment artifacts. The maintainer
**does not** currently operate any of these — they ship as starting points
for adopters who want to host closegate themselves.

| File | Purpose |
|---|---|
| `Dockerfile` | Builds a stateless read-only demo image (saas pack seeded; canned-response LLM by default). Used by adopters running `docker run closegate/demo` or by `fly.toml` below. |
| `fly.toml` | fly.io deployment config matching `Dockerfile`. Edit `app = "closegate-demo-CHANGEME"` before deploying — the name must be unique to your account. |
| `docs-pages.yml` *(reserved)* | GitHub Pages deploy spec for the mkdocs site lives at `.github/workflows/documentation-deploy.yml`. This filename is reserved for future symmetry. |

## Quickstart: docker

```sh
docker build -t closegate/demo -f deploy/Dockerfile .
docker run --rm -p 8000:8000 -p 8001:8001 -p 5173:5173 closegate/demo
# → http://127.0.0.1:5173
```

In canned-response mode (default) the demo runs with no API key, ideal for
giving stakeholders a quick look. To switch to live LLM mode:

```sh
docker run --rm -p 5173:5173 \
  -e CLOSEGATE_LIVE_LLM=1 \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  closegate/demo
```

## Quickstart: fly.io

```sh
# Once
fly launch --copy-config --no-deploy
fly secrets set ANTHROPIC_API_KEY=sk-ant-...   # if you want live LLM mode

# Then
fly deploy
```

The hosted demo URL ends up at `https://<your-app>.fly.dev`. Wire it to a
custom domain via `fly certs add`.

## Quickstart: Render / Railway

Both platforms understand `Dockerfile` directly. Point them at this repo and
set the Dockerfile path to `deploy/Dockerfile`. Environment variables are the
same as for fly.

## Self-host warning

The hosted-demo configuration is **read-only seeded data**. Do **not** point
this image at real financial data without:

1. Replacing the seed pack with your real data via the M3 ingestion adapters
2. Provisioning real per-user actors via your IdP (kill `human:demo-user`)
3. Pinning `CLOSEGATE_AGENT_MODEL`
4. Setting up backups for `data/recon.db` to immutable cold storage
5. Putting the MCP server behind a VPN / service mesh

See [SECURITY.md](../SECURITY.md) — "Running closegate against real data".
