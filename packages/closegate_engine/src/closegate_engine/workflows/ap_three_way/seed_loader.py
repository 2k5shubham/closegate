"""Load AP synthetic data (seeds/<pack>/ap/) into recon.db's ap_records table.

Mirrors `closegate_engine.store.seed.load_entries_into_db` but for the AP
workflow. Idempotent — re-running upserts the same records.

Usage from CLI: ``closegate-engine ap-seed --pack saas``
Usage from Python::

    from closegate_engine.store import db as dbmod
    from closegate_engine.workflows.ap_three_way.seed_loader import load_ap_pack

    cx = dbmod.connect(Path("data/recon.db"))
    counts = load_ap_pack(cx, pack_dir=Path("seeds/saas/ap"))
    # {"vendor_master": 11, "purchase_order": 38, "invoice": 36,
    #  "goods_receipt": 34}
"""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from closegate_engine.store import db as dbmod
from closegate_engine.workflows.ap_three_way.models import (
    GoodsReceipt,
    Invoice,
    PurchaseOrder,
    VendorMaster,
)
from closegate_engine.workflows.ap_three_way.repos import (
    GoodsReceiptRepo,
    InvoiceRepo,
    POrepo,
    VendorMasterRepo,
)


def _read_json(path: Path) -> list[dict]:
    """Read a JSON file with parse_float=Decimal so amounts stay Decimal."""
    return json.loads(path.read_text(), parse_float=Decimal)


def load_ap_pack(cx: sqlite3.Connection, *, pack_dir: Path) -> dict[str, int]:
    """Load the four AP JSON files from ``pack_dir`` into ``ap_records``.

    Order matters for FK-style integrity: vendor_master → purchase_orders →
    goods_receipts → invoices. The matchers don't enforce FKs at the
    schema level (the polymorphic table can't), so the seed loader
    enforces ordering as a best-practice.
    """
    counts = {
        "vendor_master": 0,
        "purchase_order": 0,
        "invoice": 0,
        "goods_receipt": 0,
    }

    vm_path = pack_dir / "vendor_master.json"
    po_path = pack_dir / "purchase_orders.json"
    gr_path = pack_dir / "goods_receipts.json"
    inv_path = pack_dir / "invoices.json"

    for required in (vm_path, po_path, gr_path, inv_path):
        if not required.is_file():
            raise FileNotFoundError(
                f"AP pack at {pack_dir} is missing {required.name} — "
                f"run `python -m seeds.ap_generator --pack <name>` to regenerate."
            )

    with dbmod.tx(cx):
        # Vendor masters
        for v_data in _read_json(vm_path):
            vm = VendorMaster.model_validate(v_data)
            VendorMasterRepo.upsert(cx, vm)
            counts["vendor_master"] += 1

        # Purchase orders
        for po_data in _read_json(po_path):
            po = PurchaseOrder.model_validate(po_data)
            POrepo.upsert(cx, po)
            counts["purchase_order"] += 1

        # Goods receipts (precede invoices per receiving sequence)
        for gr_data in _read_json(gr_path):
            gr = GoodsReceipt.model_validate(gr_data)
            GoodsReceiptRepo.upsert(cx, gr)
            counts["goods_receipt"] += 1

        # Invoices
        for inv_data in _read_json(inv_path):
            inv = Invoice.model_validate(inv_data)
            InvoiceRepo.upsert(cx, inv)
            counts["invoice"] += 1

    return counts
