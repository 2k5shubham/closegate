---
title: closegate community — discussions, contributions, office hours
description: How to participate in the closegate open-source community — GitHub Discussions, contribution paths, RFC process, security disclosure, and maintainer cadence.
---

# Community

<div class="answer-box" markdown>
**closegate is a young open-source project building in public.** Finance
teams deserve a credible OSS reference for AI-assisted close work, and
defensible chokepoints aren't built in isolation. This page is the map
of where conversation happens, how to contribute (typo fixes, adapters,
RFC-grade changes), where to file security issues, and what the
maintainer-response cadence looks like pre-1.0.
</div>

## Where conversation happens

| Channel | Purpose |
|---|---|
| [GitHub Discussions](https://github.com/esploro-group/closegate/discussions) | Questions, use cases, "how do I…" — most likely place for a maintainer reply |
| [GitHub Issues](https://github.com/esploro-group/closegate/issues) | Bugs + feature requests with reproduction steps |
| [Office hours](https://github.com/esploro-group/closegate/discussions/categories/office-hours) | Monthly community call (post-traction; see Discussions for schedule) |
| [Security disclosures](https://github.com/esploro-group/closegate/blob/main/SECURITY.md#reporting-a-vulnerability) | **Not** GitHub Issues — see `SECURITY.md` |

## How to contribute

The short version is in [`CONTRIBUTING.md`](https://github.com/esploro-group/closegate/blob/main/CONTRIBUTING.md).
The fuller version:

### Small fixes (typo, doc clarification, missing test)

Open a PR. Reference the line you fixed. We merge these on a daily
cadence when the maintainer is online.

### New ingestion adapters or starter policies

Open an issue first describing your use case. The pattern is well-
established (see the
[vendor adapter scaffolds](https://github.com/esploro-group/closegate/tree/main/packages/closegate_engine/src/closegate_engine/ingest/vendors)
and the
[policy library](../policy-library/overview.md)) so the discussion is
short. Then PR.

### Anything that changes the public API or `policy.yaml` shape

This needs an [RFC](https://github.com/esploro-group/closegate/tree/main/docs/rfcs).
Use the [template](https://github.com/esploro-group/closegate/blob/main/docs/rfcs/0000-template.md).
The process is intentionally slow — RFCs typically sit in stage 1-2
for weeks while the design firms up. The cost of shipping a bad
chokepoint is greater than the cost of patient deliberation.

### Documentation translations

Land on the docs site under `documentation/<page>.<locale>.md` (e.g.
`documentation/index.de.md`). The `mkdocs-static-i18n` plugin is
pre-wired in `mkdocs.yml` (commented). See
[Internationalization](internationalization.md) for the staging.

### Security issues

Email the address in [`SECURITY.md`](https://github.com/esploro-group/closegate/blob/main/SECURITY.md).
Never post security issues to GitHub.

## What we appreciate

- **Reproductions over reports.** A failing test in your PR cuts
  triage time by an order of magnitude.
- **Use-case framing.** "I'm a controller at X-shaped company doing Y;
  closegate doesn't let me Z" is far more useful than "Z would be a
  good feature."
- **Patience.** We're solo-maintained pre-1.0. A 5-business-day
  response window is the goal; outliers happen.

## Code of conduct

[`CODE_OF_CONDUCT.md`](https://github.com/esploro-group/closegate/blob/main/CODE_OF_CONDUCT.md)
applies in every project space. Short version: be respectful, be
specific about technical disagreements, and assume good faith. Report
violations via the contact in `SECURITY.md`.

## Maintainership

Solo-maintained today. A formal maintainer organization forms at v1.0;
the criteria for joining will be published at that point. Until then,
response times reflect the solo-maintainer reality.

## Why open source

[That's its own page.](why-open-source.md)

## FINOS

closegate is listed in the [FINOS Project Hub](https://www.finos.org/hosted-projects)
as a community project. The relationship — including which adjacent FINOS
projects (CDM, Legend, Common Cloud Controls) inform closegate's design,
and why we have not pursued hosted-project incubation — is documented in
[the FINOS positioning page](finos.md).
