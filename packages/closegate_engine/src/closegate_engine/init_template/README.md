# ${PROJECT_NAME}

A closegate deployment for ${COMPANY_NAME}.

Initialized by `closegate-engine init` on ${INIT_DATE}.

## Quickstart

```sh
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY=sk-ant-...

# Create data/recon.db and load reconciliation + AP synthetic data.
# `ap seed` reads seeds/<pack>/ap/ from a clone of the closegate repository;
# the AP demo pack is not bundled in the closegate-engine wheel yet.
closegate-engine seed
closegate-engine ap seed

# Validate the schema, the matching spec and the audit-log triggers
closegate-engine validate

# Run the matchers
closegate-engine recon
closegate-engine ap match-all

# Status snapshots
closegate-engine state
closegate-engine ap status
```

## What's in this directory

```
${PROJECT_NAME}/
├── README.md              # this file
├── .env.example           # secret-sample (copy to .env; do not commit)
├── .gitignore             # secrets, data, build artifacts
├── policy/
│   └── policy.yaml        # YOUR CONTRACT — edit per your team's actuals
└── data/                  # SQLite databases (gitignored, created on first run)
```

## What to customize before going live

1. **`policy/policy.yaml`** — replace the materiality threshold + sensitive
   accounts + entity timezone with your actuals. The audit committee
   should sign off on this file before production use.
2. **`.env`** — wire `ANTHROPIC_API_KEY`, `CLOSEGATE_AGENT_MODEL` (pin
   the version), `CLOSEGATE_ACTOR_ID` (replace `human:demo-user` with
   real per-user IdP identity).
3. **Backups** — configure your backup pipeline to write `data/recon.db`
   to immutable cold storage with 7-year retention (financial-services
   norm per SEC 17 CFR 240.17a-4).

## Next steps

- Read the [policy library overview](https://docs.esploro.group/closegate/policy-library/overview/)
  to pick the right starter policy for your company shape.
- Walk through the [30/60/90 pilot plan](https://docs.esploro.group/closegate/adoption/30-60-90-pilot-plan/)
  for a defensible deployment sequence.
- Brief your auditor early — see the [auditor one-pager](https://docs.esploro.group/closegate/for-auditors/one-pager/).
- Review the [SECURITY.md threat model](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)
  before pointing closegate at real production data.

## Production checklist

Before going live:

- [ ] Audit committee has reviewed + approved `policy/policy.yaml`
- [ ] `human:demo-user` deactivated; real per-user actors wired to your IdP
- [ ] `ANTHROPIC_API_KEY` lives in your secrets manager (not `.env`)
- [ ] `CLOSEGATE_AGENT_MODEL` pinned to a specific version
- [ ] Backup pipeline configured for `data/recon.db`
- [ ] `closegate-engine audit verify` runs nightly
- [ ] `closegate-engine eval run --dimension all` runs nightly
- [ ] `closegate-engine sweeper aged-exception` runs nightly
- [ ] Incident playbook reviewed by on-call + audit
- [ ] AI risk register entry approved by CISO + audit committee

See [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)
for the full go-live checklist.

## Support

closegate is open-source software (alpha). For framework issues, file at
<https://github.com/esploro-group/closegate/issues>. For security issues, see
[SECURITY.md disclosure policy](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#reporting-a-vulnerability).
