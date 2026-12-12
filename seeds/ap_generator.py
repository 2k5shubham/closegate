"""AP synthetic-data generator (M3.2).

Generates VendorMaster + PurchaseOrder + Invoice + GoodsReceipt records
that exercise all 7 ``MatchOutcome`` paths. Deterministic via ``--seed N``;
produces JSON files that the AP workflow's ingestion adapters consume.

Outputs (per pack):

- ``ap/vendor_master.json`` — vendor records with bank details
- ``ap/purchase_orders.json`` — PO records with line items
- ``ap/invoices.json`` — invoice records with line items
- ``ap/goods_receipts.json`` — GR records with received quantities
- ``ap/anomalies.md`` — documents the deliberate match-failure scenarios

Design philosophy mirrors the reconciliation generator:

- **Deterministic** — same seed → byte-identical output
- **Decimal-safe** — all amounts as strings on the wire
- **Adversarial** — every ``MatchOutcome`` value is exercised by at least
  one seeded record set

Usage::

    python -m seeds.ap_generator --pack saas --seed 42 --out seeds/saas/ap

Today this only generates for the ``saas`` pack; ``acme``, ``holdco``,
``fintech`` AP data lands in subsequent M3.2 sub-milestones.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from faker import Faker

# ---------------------------------------------------------------------------
# Vendor catalog (saas pack — B2B SaaS infra suppliers)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VendorSpec:
    """A vendor with deterministic name + bank details."""

    vendor_id: str
    name: str
    iban: str
    swift: str


_SAAS_VENDORS = [
    VendorSpec("VEN-AWS-001", "AWS", "GB29NWBK60161331926819", "NWBKGB2L"),
    VendorSpec("VEN-DDG-001", "Datadog Inc.", "DE89370400440532013000", "COBADEFFXXX"),
    VendorSpec("VEN-GH-001", "GitHub, Inc.", "FR1420041010050500013M02606", "PSSTFRPP"),
    VendorSpec("VEN-VRC-001", "Vercel Inc.", "ES9121000418450200051332", "CAIXESBBXXX"),
    VendorSpec("VEN-PG-001", "PagerDuty", "IT60X0542811101000000123456", "BPMOIT22XXX"),
    VendorSpec("VEN-LIN-001", "Linear, Inc.", "NL91ABNA0417164300", "ABNANL2A"),
    VendorSpec("VEN-NTN-001", "Notion Labs", "DK5000400440116243", "DABADKKK"),
    VendorSpec("VEN-OFC-001", "Office Supplies Co", "GB10MIDL40051512345678", "MIDLGB22"),
    VendorSpec("VEN-CON-001", "Contractor — Alice Chen", "US12345678901234567890", "USAAUS44XXX"),
    VendorSpec("VEN-CON-002", "Contractor — Bob Lopez", "US98765432109876543210", "USAAUS44XXX"),
    VendorSpec("VEN-PWR-001", "Pacific Power & Light", "US44455566677788889999", "BOFAUS3N"),
]


# Common SKUs the saas pack vendors sell
_SAAS_SKUS_BY_VENDOR: dict[str, list[tuple[str, str, Decimal]]] = {
    "VEN-AWS-001": [
        ("AWS-EC2-T3-MED", "EC2 t3.medium hour", Decimal("0.0416")),
        ("AWS-S3-GB-MO", "S3 storage GB/month", Decimal("0.023")),
        ("AWS-RDS-DB-T3", "RDS db.t3.medium hour", Decimal("0.082")),
    ],
    "VEN-DDG-001": [
        ("DDG-INFRA-PRO", "Infrastructure Pro per host/month", Decimal("18.00")),
        ("DDG-APM-PRO", "APM Pro per host/month", Decimal("31.00")),
    ],
    "VEN-GH-001": [
        ("GH-ENT-USER-MO", "Enterprise per user/month", Decimal("21.00")),
        ("GH-ACT-MIN", "Actions minute (Linux)", Decimal("0.008")),
    ],
    "VEN-VRC-001": [
        ("VRC-ENT-MO", "Enterprise team per month", Decimal("3500.00")),
    ],
    "VEN-PG-001": [
        ("PG-PRO-USER", "Professional per user/month", Decimal("21.00")),
    ],
    "VEN-LIN-001": [
        ("LIN-STD-USER", "Standard per user/month", Decimal("8.00")),
    ],
    "VEN-NTN-001": [
        ("NTN-TEAM-USER", "Team per user/month", Decimal("8.00")),
    ],
    "VEN-OFC-001": [
        ("OFC-COFFEE-LB", "Coffee beans per pound", Decimal("18.50")),
        ("OFC-SNACKS-CT", "Office snacks crate", Decimal("125.00")),
    ],
    "VEN-CON-001": [
        ("CON-DEV-HR", "Senior engineering hour", Decimal("175.00")),
    ],
    "VEN-CON-002": [
        ("CON-DEV-HR", "Senior engineering hour", Decimal("175.00")),
    ],
    "VEN-PWR-001": [
        ("PWR-KWH", "Kilowatt-hour", Decimal("0.18")),
    ],
}


# Map vendor → typical GL account (the LLM proposes; this is just the seed
# expectation for the test_cases.json).
_SAAS_VENDOR_TO_ACCOUNT = {
    "VEN-AWS-001": "5010",  # AWS Infrastructure
    "VEN-DDG-001": "5020",  # SaaS Tooling
    "VEN-GH-001": "5020",
    "VEN-VRC-001": "5020",
    "VEN-PG-001": "5020",
    "VEN-LIN-001": "5020",
    "VEN-NTN-001": "5020",
    "VEN-OFC-001": "6020",  # Office expense (added to chart elsewhere)
    "VEN-CON-001": "5030",  # Contractor Fees
    "VEN-CON-002": "5030",
    "VEN-PWR-001": "5040",  # Utilities
}


# ---------------------------------------------------------------------------
# Generation primitives
# ---------------------------------------------------------------------------


def _amount_str(d: Decimal) -> str:
    """Canonical 2dp currency string."""
    return str(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _ts(rng: random.Random, day: int, hour_low: int = 8, hour_high: int = 18) -> str:
    """Compose a deterministic timestamp anchored in April-May 2026.

    `day` may be any positive int — we let timedelta carry overflow into May
    so synthetic invoice/receipt date arithmetic ('invoice_day + 30' for the
    due date, 'invoice_day - 5' for the GR) doesn't blow up on month boundaries.
    """
    base = datetime(2026, 4, 1, tzinfo=UTC) + timedelta(days=max(day - 1, 0))
    dt = base + timedelta(
        hours=rng.randint(hour_low, hour_high),
        minutes=rng.randint(0, 59),
    )
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Per-record generators
# ---------------------------------------------------------------------------


@dataclass
class _Generated:
    vendor_master: list[dict] = field(default_factory=list)
    purchase_orders: list[dict] = field(default_factory=list)
    invoices: list[dict] = field(default_factory=list)
    goods_receipts: list[dict] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)


def _vendor_master_records(vendors: list[VendorSpec]) -> list[dict]:
    """Vendor master is the source of truth for bank details."""
    return [
        {
            "vendor_id": v.vendor_id,
            "name": v.name,
            "bank_iban": v.iban,
            "bank_swift": v.swift,
            "last_changed_by": "human:vp-finance@northwind",
            "last_changed_at": "2026-01-15T12:00:00Z",
        }
        for v in vendors
    ]


def _build_po(
    rng: random.Random,
    *,
    po_n: int,
    vendor: VendorSpec,
    requestor: str,
    approver: str,
) -> dict:
    """One PO with 1-3 line items."""
    skus = _SAAS_SKUS_BY_VENDOR[vendor.vendor_id]
    n_lines = rng.randint(1, min(3, len(skus)))
    chosen = rng.sample(skus, n_lines)
    lines: list[dict] = []
    total = Decimal(0)
    for i, (sku, desc, unit_price) in enumerate(chosen, start=1):
        qty = Decimal(rng.randint(1, 50))
        line_total = qty * unit_price
        total += line_total
        lines.append(
            {
                "line_no": i,
                "sku": sku,
                "description": desc,
                "quantity": str(qty),
                "unit_price": _amount_str(unit_price),
                "currency": "USD",
                "total": _amount_str(line_total),
            }
        )
    day = rng.randint(1, 10)
    return {
        "po_id": f"PO-2026-04-{po_n:04d}",
        "vendor_id": vendor.vendor_id,
        "vendor_name": vendor.name,
        "issued_at": _ts(rng, day),
        "requested_by": requestor,
        "approved_by": approver,
        "state": "APPROVED",
        "lines": lines,
        "currency": "USD",
        "total": _amount_str(total),
        "entity_id": "us-parent",
    }


def _build_clean_invoice(
    rng: random.Random,
    *,
    invoice_n: int,
    po: dict,
    vendor: VendorSpec,
) -> tuple[dict, dict]:
    """Returns (invoice, gr) where invoice perfectly matches PO + GR.

    The 60% happy-path scenario: invoice quantities = received quantities =
    PO quantities; prices match within tolerance.
    """
    inv_lines = []
    gr_lines = []
    inv_total = Decimal(0)
    for line in po["lines"]:
        qty = Decimal(line["quantity"])
        unit_price = Decimal(line["unit_price"])
        line_total = qty * unit_price
        inv_total += line_total
        inv_lines.append(
            {
                "line_no": line["line_no"],
                "po_line_no": line["line_no"],
                "sku": line["sku"],
                "description": line["description"],
                "quantity": str(qty),
                "unit_price": _amount_str(unit_price),
                "currency": "USD",
                "total": _amount_str(line_total),
                "gl_account_code": _SAAS_VENDOR_TO_ACCOUNT.get(vendor.vendor_id),
            }
        )
        gr_lines.append(
            {
                "line_no": line["line_no"],
                "po_line_no": line["line_no"],
                "sku": line["sku"],
                "quantity_received": str(qty),
            }
        )
    invoice_day = rng.randint(15, 27)
    invoice = {
        "invoice_id": f"INV-2026-04-{invoice_n:04d}",
        "vendor_id": vendor.vendor_id,
        "vendor_name": vendor.name,
        "po_id": po["po_id"],
        "invoice_number": f"{vendor.vendor_id}-2026-{invoice_n:04d}",
        "received_at": _ts(rng, invoice_day),
        "invoice_date": _ts(rng, invoice_day - 1),
        "due_date": _ts(rng, invoice_day + 30),
        "state": "RECEIVED",
        "lines": inv_lines,
        "currency": "USD",
        "total": _amount_str(inv_total),
        "bank_iban": vendor.iban,
        "bank_swift": vendor.swift,
        "entity_id": "us-parent",
    }
    gr = {
        "gr_id": f"GR-2026-04-{invoice_n:04d}",
        "po_id": po["po_id"],
        "received_at": _ts(rng, invoice_day - 5),
        "received_by": "human:warehouse-receiver",
        "state": "RECORDED",
        "lines": gr_lines,
    }
    return invoice, gr


# ---------------------------------------------------------------------------
# Adversarial scenarios — one per MatchOutcome
# ---------------------------------------------------------------------------


def _build_anomaly_price_variance(
    rng: random.Random,
    *,
    n: int,
    vendor: VendorSpec,
    po: dict,
) -> tuple[dict, dict]:
    """Invoice unit price is 10% above PO — outside the 0.5% tolerance."""
    invoice, gr = _build_clean_invoice(rng, invoice_n=n, po=po, vendor=vendor)
    invoice["invoice_id"] = f"INV-2026-04-ANOM-PRC-{n:02d}"
    # Anomaly GRs need distinct ids — clean invoices reuse the n=1..30 namespace
    gr["gr_id"] = f"GR-2026-04-ANOM-PRC-{n:02d}"
    # Bump first line's unit price by 10%
    first_line = invoice["lines"][0]
    bumped = Decimal(first_line["unit_price"]) * Decimal("1.10")
    first_line["unit_price"] = _amount_str(bumped)
    first_line["total"] = _amount_str(Decimal(first_line["quantity"]) * bumped)
    invoice["total"] = _amount_str(
        sum((Decimal(ln["total"]) for ln in invoice["lines"]), Decimal(0))
    )
    return invoice, gr


def _build_anomaly_quantity_variance(
    rng: random.Random,
    *,
    n: int,
    vendor: VendorSpec,
    po: dict,
) -> tuple[dict, dict]:
    """Invoice quantities exceed received — over-billing."""
    invoice, gr = _build_clean_invoice(rng, invoice_n=n, po=po, vendor=vendor)
    invoice["invoice_id"] = f"INV-2026-04-ANOM-QTY-{n:02d}"
    gr["gr_id"] = f"GR-2026-04-ANOM-QTY-{n:02d}"
    # Invoice for 50% more than received
    first_line = invoice["lines"][0]
    inflated_qty = Decimal(first_line["quantity"]) * Decimal("1.5")
    first_line["quantity"] = str(inflated_qty)
    first_line["total"] = _amount_str(inflated_qty * Decimal(first_line["unit_price"]))
    invoice["total"] = _amount_str(
        sum((Decimal(ln["total"]) for ln in invoice["lines"]), Decimal(0))
    )
    return invoice, gr


def _build_anomaly_po_not_found(
    rng: random.Random,
    *,
    n: int,
    vendor: VendorSpec,
) -> dict:
    """Invoice references a PO that doesn't exist."""
    invoice = {
        "invoice_id": f"INV-2026-04-ANOM-NOPO-{n:02d}",
        "vendor_id": vendor.vendor_id,
        "vendor_name": vendor.name,
        "po_id": "PO-MISSING-9999",
        "invoice_number": f"{vendor.vendor_id}-ROGUE-{n:04d}",
        "received_at": _ts(rng, 20),
        "invoice_date": _ts(rng, 19),
        "due_date": _ts(rng, 50),
        "state": "RECEIVED",
        "lines": [
            {
                "line_no": 1,
                "po_line_no": 1,
                "sku": "MYSTERY-SKU",
                "description": "Service we don't recognize",
                "quantity": "10",
                "unit_price": "100.00",
                "currency": "USD",
                "total": "1000.00",
                "gl_account_code": None,
            }
        ],
        "currency": "USD",
        "total": "1000.00",
        "bank_iban": vendor.iban,
        "bank_swift": vendor.swift,
        "entity_id": "us-parent",
    }
    return invoice


def _build_anomaly_gr_not_found(
    rng: random.Random,
    *,
    n: int,
    vendor: VendorSpec,
    po: dict,
) -> dict:
    """Invoice exists, PO exists, but no GR — vendor invoiced before delivery."""
    invoice, _ = _build_clean_invoice(rng, invoice_n=n, po=po, vendor=vendor)
    invoice["invoice_id"] = f"INV-2026-04-ANOM-NOGR-{n:02d}"
    # No GR returned — caller knows to skip the GR for this scenario
    return invoice


def _build_anomaly_vendor_mismatch(
    rng: random.Random,
    *,
    n: int,
    real_vendor: VendorSpec,
    impostor_vendor: VendorSpec,
    po: dict,
) -> tuple[dict, dict]:
    """PO is for vendor A; invoice claims to be from vendor B."""
    invoice, gr = _build_clean_invoice(rng, invoice_n=n, po=po, vendor=real_vendor)
    invoice["invoice_id"] = f"INV-2026-04-ANOM-VEN-{n:02d}"
    gr["gr_id"] = f"GR-2026-04-ANOM-VEN-{n:02d}"
    invoice["vendor_id"] = impostor_vendor.vendor_id
    invoice["vendor_name"] = impostor_vendor.name
    invoice["bank_iban"] = impostor_vendor.iban
    invoice["bank_swift"] = impostor_vendor.swift
    return invoice, gr


def _build_anomaly_vendor_bank_change(
    rng: random.Random,
    *,
    n: int,
    vendor: VendorSpec,
    po: dict,
) -> tuple[dict, dict]:
    """Invoice has different bank IBAN than vendor master — account-takeover."""
    invoice, gr = _build_clean_invoice(rng, invoice_n=n, po=po, vendor=vendor)
    invoice["invoice_id"] = f"INV-2026-04-ANOM-BANK-{n:02d}"
    gr["gr_id"] = f"GR-2026-04-ANOM-BANK-{n:02d}"
    # Adversarial: bank details now point to attacker
    invoice["bank_iban"] = "GB00ATTACK00000000000000"
    invoice["bank_swift"] = "ATTACKGB00"
    return invoice, gr


# ---------------------------------------------------------------------------
# Top-level generation
# ---------------------------------------------------------------------------


def generate(seed: int, *, n_clean_invoices: int = 30) -> _Generated:
    """Generate the full AP data set for the saas pack."""
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)
    out = _Generated()

    # 1. Vendor master
    out.vendor_master = _vendor_master_records(_SAAS_VENDORS)

    # 2. Generate POs (one per invoice; could share but keeps the demo simple)
    requestor = "human:requestor@northwind"
    approver = "human:vp-finance@northwind"
    pos: list[dict] = []
    for i in range(1, n_clean_invoices + 1):
        vendor = rng.choice(_SAAS_VENDORS)
        pos.append(_build_po(rng, po_n=i, vendor=vendor, requestor=requestor, approver=approver))
    out.purchase_orders.extend(pos)

    # 3. Generate clean invoices + GRs (the happy path)
    for i, po in enumerate(pos, start=1):
        vendor = next(v for v in _SAAS_VENDORS if v.vendor_id == po["vendor_id"])
        invoice, gr = _build_clean_invoice(rng, invoice_n=i, po=po, vendor=vendor)
        out.invoices.append(invoice)
        out.goods_receipts.append(gr)

    # 4. Adversarial scenarios — one per MatchOutcome failure mode
    seq = n_clean_invoices + 1

    # Build extra POs to reuse for the adversarial scenarios
    extra_pos = []
    for j in range(8):
        vendor = rng.choice(_SAAS_VENDORS)
        extra_pos.append(
            _build_po(rng, po_n=seq + j, vendor=vendor, requestor=requestor, approver=approver)
        )
    out.purchase_orders.extend(extra_pos)

    # PRICE_VARIANCE
    inv, gr = _build_anomaly_price_variance(
        rng,
        n=1,
        vendor=next(v for v in _SAAS_VENDORS if v.vendor_id == extra_pos[0]["vendor_id"]),
        po=extra_pos[0],
    )
    out.invoices.append(inv)
    out.goods_receipts.append(gr)
    out.anomalies.append(
        {
            "name": "price_variance",
            "invoice_id": inv["invoice_id"],
            "summary": (
                "Vendor invoiced at 10% above PO unit price — outside the 0.5% "
                "tolerance. Expected outcome: PRICE_VARIANCE → T2 HITL."
            ),
        }
    )

    # QUANTITY_VARIANCE
    inv, gr = _build_anomaly_quantity_variance(
        rng,
        n=1,
        vendor=next(v for v in _SAAS_VENDORS if v.vendor_id == extra_pos[1]["vendor_id"]),
        po=extra_pos[1],
    )
    out.invoices.append(inv)
    out.goods_receipts.append(gr)
    out.anomalies.append(
        {
            "name": "quantity_variance",
            "invoice_id": inv["invoice_id"],
            "summary": (
                "Invoiced quantity is 50% above received quantity — over-billing. "
                "Expected outcome: QUANTITY_VARIANCE → T2 HITL."
            ),
        }
    )

    # PO_NOT_FOUND
    inv = _build_anomaly_po_not_found(rng, n=1, vendor=_SAAS_VENDORS[0])
    out.invoices.append(inv)
    out.anomalies.append(
        {
            "name": "po_not_found",
            "invoice_id": inv["invoice_id"],
            "summary": (
                "Invoice references PO-MISSING-9999 which doesn't exist in the "
                "buyer's PO ledger. Expected outcome: PO_NOT_FOUND → T2 HITL."
            ),
        }
    )

    # GR_NOT_FOUND (invoice + PO present; GR deliberately omitted)
    inv = _build_anomaly_gr_not_found(
        rng,
        n=1,
        vendor=next(v for v in _SAAS_VENDORS if v.vendor_id == extra_pos[2]["vendor_id"]),
        po=extra_pos[2],
    )
    out.invoices.append(inv)
    out.anomalies.append(
        {
            "name": "gr_not_found",
            "invoice_id": inv["invoice_id"],
            "summary": (
                "Vendor invoiced before goods were received — no GR exists yet. "
                "Expected outcome: GR_NOT_FOUND → T2 HITL."
            ),
        }
    )

    # VENDOR_MISMATCH
    real = next(v for v in _SAAS_VENDORS if v.vendor_id == extra_pos[3]["vendor_id"])
    impostor = _SAAS_VENDORS[(_SAAS_VENDORS.index(real) + 1) % len(_SAAS_VENDORS)]
    inv, gr = _build_anomaly_vendor_mismatch(
        rng, n=1, real_vendor=real, impostor_vendor=impostor, po=extra_pos[3]
    )
    out.invoices.append(inv)
    out.goods_receipts.append(gr)
    out.anomalies.append(
        {
            "name": "vendor_mismatch",
            "invoice_id": inv["invoice_id"],
            "summary": (
                f"Invoice claims vendor {impostor.vendor_id} but PO is for "
                f"{real.vendor_id}. Expected outcome: VENDOR_MISMATCH → T2 HITL."
            ),
        }
    )

    # VENDOR_BANK_CHANGE — the security-sensitive scenario
    inv, gr = _build_anomaly_vendor_bank_change(
        rng,
        n=1,
        vendor=next(v for v in _SAAS_VENDORS if v.vendor_id == extra_pos[4]["vendor_id"]),
        po=extra_pos[4],
    )
    out.invoices.append(inv)
    out.goods_receipts.append(gr)
    out.anomalies.append(
        {
            "name": "vendor_bank_change",
            "invoice_id": inv["invoice_id"],
            "summary": (
                "Invoice bank IBAN differs from vendor master — likely "
                "account-takeover. Expected outcome: VENDOR_BANK_CHANGE → T2 "
                "HITL with out-of-band verification required."
            ),
        }
    )

    return out


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _write(out_dir: Path, gen: _Generated, seed: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "vendor_master.json").write_text(json.dumps(gen.vendor_master, indent=2))
    (out_dir / "purchase_orders.json").write_text(
        json.dumps(gen.purchase_orders, separators=(",", ":"))
    )
    (out_dir / "invoices.json").write_text(json.dumps(gen.invoices, separators=(",", ":")))
    (out_dir / "goods_receipts.json").write_text(
        json.dumps(gen.goods_receipts, separators=(",", ":"))
    )
    anomalies_md = (
        "# AP synthetic data — seeded anomalies\n\n"
        f"Generated deterministically with `--seed {seed}`. Each anomaly "
        "exercises a specific `MatchOutcome` failure path; closegate's "
        "deterministic matcher should classify each correctly without LLM "
        "involvement.\n\n"
        "| # | Anomaly | Invoice | Description |\n"
        "|---|---|---|---|\n"
    )
    for i, a in enumerate(gen.anomalies, start=1):
        anomalies_md += f"| {i} | `{a['name']}` | `{a['invoice_id']}` | {a['summary']} |\n"
    (out_dir / "anomalies.md").write_text(anomalies_md)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="closegate AP synthetic data generator")
    p.add_argument(
        "--pack",
        choices=["saas"],
        default="saas",
        help="Which seed pack to extend (saas only for M3.2 alpha)",
    )
    p.add_argument("--seed", type=int, default=42, help="Deterministic seed (default 42)")
    p.add_argument(
        "--out", type=Path, default=None, help="Output directory (default seeds/<pack>/ap)"
    )
    p.add_argument(
        "--invoices", type=int, default=30, help="Number of clean (happy-path) invoices to generate"
    )
    args = p.parse_args(argv)

    out_dir = args.out or (Path(__file__).resolve().parent / args.pack / "ap")
    gen = generate(args.seed, n_clean_invoices=args.invoices)
    _write(out_dir, gen, seed=args.seed)
    print(
        f"Wrote {len(gen.vendor_master)} vendors, {len(gen.purchase_orders)} POs, "
        f"{len(gen.invoices)} invoices ({len(gen.anomalies)} adversarial), "
        f"{len(gen.goods_receipts)} GRs to {out_dir}"
    )


if __name__ == "__main__":
    main()
