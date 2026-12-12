---
title: closegate SOC 2 readiness mapping — TSC gap analysis + 12-month path
description: SOC 2 Type 2 readiness gap analysis for closegate adopters — TSC mapping, 12-month observation path, evidence packages, cost expectations, and out-of-scope items.
---

# SOC 2 readiness mapping

<div class="answer-box" markdown>
**What an adopter needs in place — beyond deploying closegate — to get
through SOC 2 Type 2 attestation.** The closegate *library* cannot be
attested; the *deployment* of closegate is what gets attested. This
page is the gap analysis: which Trust Services Criteria closegate
covers out of the box, what organizational controls only your team can
enforce, and the typical 12-month path from Type 1 readiness to Type 2
attestation.
</div>

This is **not** legal or audit advice. It's an opinionated ops checklist
based on what's worked for adopters of similar OSS infrastructure
(supabase, hashicorp vault, postgres). Validate every item with your
auditor before treating it as authoritative.

## What closegate gives you out of the box

The architecture commits map directly to SOC 2 Trust Services Criteria.
The full mapping lives in [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md);
this is the readiness summary.

| TSC | What closegate provides | What you still need |
|---|---|---|
| **CC1** Control Environment | — | Your security policies, your org chart, your hire/fire process |
| **CC2** Communication & Information | Verbatim policy rule text on every blocked event | Your team's training materials, your incident comms |
| **CC3** Risk Assessment | Threat model in `SECURITY.md`; eval-harness as continuous monitoring | Your AI risk register entry, your annual risk assessment |
| **CC4** Monitoring | Eval-harness reports per run; aged-exception sweeper | Schedule the eval to run nightly; alert on regression |
| **CC5** Control Activities | Policy gate enforcing SoD, materiality, sensitivity tiers | Your approver pool, your IdP integration |
| **CC6** Logical & Physical Access | Per-actor identity bound to MCP transport | Your IdP, your firewall config, your secrets manager |
| **CC7** System Operations | Tamper-evident audit log + outbox + recovery primitives | Your backup schedule, your immutable cold storage, your on-call rotation |
| **CC8** Change Management | `policy.yaml` is git-tracked + PR-reviewed | Your code-review process for `policy.yaml` changes |
| **CC9** Risk Mitigation | Policy gate + HITL primitives; structured incident response | Your insurance, your vendor risk program |

closegate satisfies the *technical* control claims; the rest are
*organizational* controls only your team can enforce.

## The 12-month readiness path

A typical pre-IPO B2B SaaS pursuing SOC 2 Type 2 alongside closegate
adoption sees this sequence:

### Months 1–3: Type 1 readiness

| Item | Owner | Status check |
|---|---|---|
| closegate piloted via the [30/60/90 plan](../adoption/30-60-90-pilot-plan.md) | Champion | All 3 phases passed |
| Identity provisioning live (Okta / Azure AD / Google Workspace) | Engineering | `human:demo-user` deactivated |
| Secrets in a manager (Vault / AWS Secrets Manager / 1Password) | Engineering | `.env` not in production deployment |
| Policy committee meets monthly to review `policy.yaml` changes | Audit Lead | Meeting minutes archived |
| AI risk register entry approved by audit committee | CFO | Per [risk register impact](../for-cfos/risk-register-impact.md) |
| External-facing `SECURITY.md` published with disclosure contact | CISO | Vulnerability inbox staffed |
| Backup pipeline writes to immutable cold storage with 7-year retention | Engineering | First test-restore documented |
| Eval harness scheduled nightly; alert on regression | Engineering | Alert routes to on-call |
| Incident playbook tested via tabletop exercise | All | Tabletop write-up archived |

**Type 1 attestation:** point-in-time, ~6 weeks engagement, ~$15-30k
auditor fee for a small company. Vanta/Drata/Secureframe automate the
evidence collection.

### Months 4–9: Type 2 observation period

The 6-month "operate as documented" window. closegate's job is to make
the evidence-collection cheap:

- Policy violations + approvals queryable via `audit_events`
- Eval reports archived per run in `evals/results/`
- Sweeper runs logged
- Outbox dispatch history retained

A typical Vanta/Drata integration pulls evidence directly from your
deployment via:

- Read-only DB access for sample `audit_events` queries
- Read-only filesystem access to `evals/results/`
- Webhook from the outbox worker on dead-letter events

Coordinate this in month 3 so the integration is live before the
observation period starts.

### Months 10–12: Type 2 attestation

The auditor samples your `audit_events`, your eval reports, your
incident-response runs, your access reviews. closegate's verbatim-rule-
text + tamper-evident-log discipline makes this sampling materially
cheaper than ERP-based reconciliation.

Expected effort during the audit:

- 4-6 hours / week of engineering time for evidence requests
- 8 hours of controller time for the walkthrough sessions
- 4 hours of CFO time for the close-out meeting

Total auditor fee for Type 2 (small company): $30-60k.

## What closegate does NOT cover

Be explicit about the boundary so your audit team can plan around it:

| Out of scope | Why | Where to find it |
|---|---|---|
| Workforce screening (background checks) | Your HR | Vanta/Drata's HRIS integration |
| Physical security | Your office / co-location vendor | Vendor SOC 2 + your own policies |
| Vendor risk management | Your procurement team | Vendor SOC 2 reports |
| Encryption at rest | Filesystem / OS layer | Encrypt the volume mount |
| TLS termination | Reverse proxy | nginx / Caddy / cloud LB config |
| LLM-provider risk | Anthropic | Anthropic's published controls |
| Data classification | Your data-governance policy | Outside closegate's scope |

Add these to your readiness checklist; closegate doesn't claim them.

## Sample evidence package by criterion

What you'd hand the auditor when they ask "show me CC6.1 evidence":

### CC6.1 — Logical access

```sql
-- Sample 25 random privileged actions from the period
SELECT a.ts, a.actor_id, a.event_type, a.match_id,
       json_extract(a.payload_json, '$.rule_text') AS rule_text
FROM audit_events a
WHERE a.event_type IN ('MATCH_CONFIRMED', 'MATCH_REJECTED',
                       'EXCEPTION_ESCALATED', 'POLICY_VIOLATION')
  AND a.ts BETWEEN ? AND ?
ORDER BY RANDOM()
LIMIT 25;
```

For each row, verify `actor_id` resolves to a real human in your IdP
+ the action was authorized per policy. Auditor walks the sample, you
narrate.

### CC4.1 — Monitoring

```sh
ls -la evals/results/  # one report per nightly run
# Auditor samples 4 reports across the period
cat evals/results/2026-04-15-*/report.md
```

For each sampled report, verify all 4 dimensions show OK + the report
shipped on the scheduled cadence. Pattern: "weekly evidence of
controls operating as designed".

### CC7.2 — Detection

```sql
-- All policy violations detected during the period
SELECT ts, actor_id, json_extract(payload_json, '$.reason') AS reason,
       json_extract(payload_json, '$.rule_text') AS rule_text
FROM audit_events
WHERE event_type = 'POLICY_VIOLATION'
  AND ts BETWEEN ? AND ?
ORDER BY ts;
```

Demonstrates the detection control: every bypass attempt is captured
with verbatim rule text. Auditor verifies non-zero rows + that each
matches an investigated incident in your incident log.

## Compliance roadmap beyond SOC 2

Many adopters need more than SOC 2:

| Standard | When | Notes |
|---|---|---|
| **SOC 2 Type 1 → Type 2** | First 12 months | The standard sequence |
| **ISO 27001** | Year 2 | International customers; overlaps with SOC 2 controls |
| **HIPAA** | If you process PHI | Out of scope for closegate; layer your own controls |
| **PCI DSS** | If you store cardholder data | Out of scope; closegate is not in the cardholder-data scope |
| **FedRAMP** | If you sell to federal customers | Six-figure investment; defer until after Series B |
| **SOX 404** | When you go public | closegate's controls are foundational; your auditor formalizes |

Sequence them; don't pursue all at once.

## Cost expectations

For a 50-person SaaS adopting closegate + SOC 2 Type 2:

| Item | Year 1 | Year 2+ |
|---|---|---|
| closegate (deployment + ops) | $32-67k | $25-40k |
| SOC 2 readiness platform (Vanta / Drata / Secureframe) | $15-30k | $15-30k |
| Type 1 audit | $15-30k | — |
| Type 2 audit | — | $30-60k |
| Engineering time on compliance | ~40 hrs | ~80 hrs |
| **Total** | **$62-127k** | **$70-130k** |

Compare against not adopting SOC 2 at all: many enterprise prospects
require it as a contract precondition, so the ROI is often a single
deal away.

## Where to go next

- [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) — the full control mapping
- [Audit evidence package](../for-auditors/audit-evidence-package.md) — what to pull and how
- [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) — threat model + go-live checklist
- [Risk register impact](../for-cfos/risk-register-impact.md) — the AI-risk conversation
- [Versioning + deprecation policy](versioning-and-deprecation.md) — pre-1.0 stability framing
