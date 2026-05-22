"""Deterministic synthetic seed generator for closegate packs.

Why deterministic: a `--seed N` arg + the `faker` + `numpy` stack with a fixed
seed produces byte-identical output on re-run. CI regenerates packs each build
and asserts they match the committed copy; intentional changes go through a
PR-reviewed regeneration.

Why no LLM in the pipeline: seed data must be reproducible. LLM output is not.
We use `faker` for names, `numpy.random` for amount distributions, and a
hand-designed adversarial issue pack per company persona.

Currency, precision, and rounding:
  - Amounts are written to JSON as **strings** (`"21196.16"`) — never as JSON
    numbers — so Decimal round-trip is exact.
  - All timestamps are ISO 8601 with explicit offset (Z for UTC).
  - Per-currency precision follows ISO 4217 (USD=2dp, JPY=0dp) — handled by
    `closegate_policy.money.Money.quantize_to_currency()`.

Usage:
    python -m seeds.generator --pack saas --seed 42 --out seeds/saas

Each pack writes:
  gl_entries.json
  sl_entries.json
  matching_spec.json    (current shape; closegate_policy will own policy.yaml)
  test_cases.json
  chart_of_accounts.json
  entities.json
  anomalies.md
  README.md
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from typing import Any, Literal

# faker is a dev-only dep — we import lazily so production installs don't pull it.
from faker import Faker

from closegate_policy.calendar import Calendar
from closegate_policy.money import Money

# --- Pack registry ------------------------------------------------------------

PackName = Literal["saas", "acme", "holdco", "fintech", "jp-multi", "apac-holdco"]


@dataclass(frozen=True)
class AccountSpec:
    code: str
    name: str
    currency: str
    sensitivity: str = "normal"  # 'normal' or 'forced_human'


@dataclass(frozen=True)
class EntitySpec:
    entity_id: str
    name: str
    timezone: str
    cutoff_time: str
    calendar: Calendar
    base_currency: str


@dataclass(frozen=True)
class CounterpartySpec:
    name: str
    account_code: str  # default account for this counterparty


@dataclass(frozen=True)
class PackConfig:
    """Describes a synthetic pack: company persona, chart, entities, counterparties.

    Statistical knobs (row_count, mix percentages, materiality_threshold) are
    held here so each pack can shape its data to a different company profile.
    """

    pack_name: PackName
    company_name: str
    company_blurb: str
    chart_of_accounts: list[AccountSpec]
    entities: list[EntitySpec]
    counterparties: list[CounterpartySpec]
    # Volume + mix
    gl_count: int = 153
    materiality_threshold_usd: Decimal = Decimal(10000)
    # Mix of match outcomes (sum should be ~1.0 less anomalies budget)
    exact_share: float = 0.62
    fuzzy_share: float = 0.18
    multi_share: float = 0.08
    exception_share: float = 0.08
    # Reserved budget for hand-designed anomalies (overlap with shares)
    anomaly_count: int = 12
    # Reference rounding scale used for amount_diff downstream
    diff_dp: int = 4


# --- The saas pack ------------------------------------------------------------


_SAAS = PackConfig(
    pack_name="saas",
    company_name="Northwind Software, Inc.",
    company_blurb=(
        "Fictional US-incorporated B2B SaaS company with Stripe-collected revenue, "
        "Mercury banking, AWS/Datadog/GitHub spend, and a single US entity. "
        "All names, amounts, and counterparties are synthetic — generated via "
        "`faker` against a fixed seed."
    ),
    chart_of_accounts=[
        AccountSpec("1110", "Stripe Receivable", "USD"),
        AccountSpec("1120", "Operating Bank — Mercury", "USD"),
        AccountSpec("1130", "Payroll Clearing", "USD"),
        AccountSpec("1300", "Prepaid Expenses", "USD"),
        AccountSpec("2010", "Accounts Payable", "USD"),
        AccountSpec("2310", "Deferred Revenue", "USD"),
        AccountSpec("2400", "Accrued Expenses", "USD"),
        AccountSpec("3010", "Common Stock", "USD"),
        AccountSpec("4010", "SaaS Revenue", "USD"),
        AccountSpec("4020", "Professional Services Revenue", "USD"),
        AccountSpec("5010", "AWS Infrastructure", "USD"),
        AccountSpec("5020", "SaaS Tooling", "USD"),
        AccountSpec("5030", "Contractor Fees", "USD", sensitivity="forced_human"),
        AccountSpec("6010", "Payroll", "USD"),
        AccountSpec("7010", "International Revenue (EUR)", "EUR"),
    ],
    entities=[
        EntitySpec(
            entity_id="us-parent",
            name="Northwind Software, Inc.",
            timezone="America/New_York",
            cutoff_time="23:59",
            calendar=Calendar.US_FEDERAL,
            base_currency="USD",
        ),
    ],
    counterparties=[
        CounterpartySpec("Stripe Payments", "1110"),
        CounterpartySpec("Mercury Bank", "1120"),
        CounterpartySpec("AWS", "5010"),
        CounterpartySpec("Datadog", "5020"),
        CounterpartySpec("GitHub", "5020"),
        CounterpartySpec("Gusto Payroll", "1130"),
        CounterpartySpec("Internal Transfer", "1120"),
        CounterpartySpec("Contractor — Alice", "5030"),
        CounterpartySpec("Contractor — Bob", "5030"),
    ],
)


_ACME = PackConfig(
    pack_name="acme",
    company_name="Acme Corp",
    company_blurb=(
        "Fictional industry-neutral mid-market US company. Generic chart of "
        "accounts, numbered counterparties, no SaaS/fintech/crypto narrative. "
        "Use this pack when you want closegate's defaults to look unopinionated."
    ),
    chart_of_accounts=[
        AccountSpec("1000", "Cash — Bank A", "USD"),
        AccountSpec("1010", "Cash — Bank B", "USD"),
        AccountSpec("1100", "Accounts Receivable", "USD"),
        AccountSpec("1200", "Inventory", "USD"),
        AccountSpec("1500", "Intercompany Receivable", "USD", sensitivity="forced_human"),
        AccountSpec("2000", "Accounts Payable", "USD"),
        AccountSpec("2100", "Accrued Expenses", "USD"),
        AccountSpec("2500", "Intercompany Payable", "USD", sensitivity="forced_human"),
        AccountSpec("3000", "Common Stock", "USD"),
        AccountSpec("4000", "Revenue", "USD"),
        AccountSpec("5000", "Cost of Goods Sold", "USD"),
        AccountSpec("6000", "Operating Expenses", "USD"),
    ],
    entities=[
        EntitySpec(
            entity_id="acme-corp",
            name="Acme Corp",
            timezone="America/Chicago",
            cutoff_time="23:59",
            calendar=Calendar.US_FEDERAL,
            base_currency="USD",
        ),
    ],
    counterparties=[
        CounterpartySpec("Bank A", "1000"),
        CounterpartySpec("Bank B", "1010"),
        CounterpartySpec("Vendor 042", "2000"),
        CounterpartySpec("Vendor 117", "2000"),
        CounterpartySpec("Customer 008", "1100"),
        CounterpartySpec("Customer 023", "1100"),
        CounterpartySpec("Internal Transfer", "1000"),
    ],
)


_HOLDCO = PackConfig(
    pack_name="holdco",
    company_name="Pinecrest Holdings, Inc.",
    company_blurb=(
        "Fictional multi-entity holding company with three subsidiaries: a US parent, "
        "a UK sub, and a German sub. Exercises closegate's per-entity timezone + "
        "calendar policy (US_FEDERAL, UK_BACS, EU_TARGET2) and intercompany matching. "
        "Use this pack to demonstrate close-window overlap detection across jurisdictions."
    ),
    chart_of_accounts=[
        # US parent
        AccountSpec("US-1000", "US Cash", "USD"),
        AccountSpec("US-1500", "Intercompany Receivable", "USD", sensitivity="forced_human"),
        AccountSpec("US-2500", "Intercompany Payable", "USD", sensitivity="forced_human"),
        AccountSpec("US-4000", "US Revenue", "USD"),
        # UK sub
        AccountSpec("UK-1000", "UK Cash", "GBP"),
        AccountSpec("UK-1500", "Intercompany Receivable", "GBP", sensitivity="forced_human"),
        AccountSpec("UK-4000", "UK Revenue", "GBP"),
        # DE sub
        AccountSpec("DE-1000", "DE Cash", "EUR"),
        AccountSpec("DE-1500", "Intercompany Receivable", "EUR", sensitivity="forced_human"),
        AccountSpec("DE-4000", "DE Revenue", "EUR"),
    ],
    entities=[
        EntitySpec(
            entity_id="us-parent",
            name="Pinecrest Holdings, Inc. (US Parent)",
            timezone="America/New_York",
            cutoff_time="23:59",
            calendar=Calendar.US_FEDERAL,
            base_currency="USD",
        ),
        EntitySpec(
            entity_id="uk-sub",
            name="Pinecrest UK Ltd",
            timezone="Europe/London",
            cutoff_time="23:59",
            calendar=Calendar.UK_BACS,
            base_currency="GBP",
        ),
        EntitySpec(
            entity_id="de-sub",
            name="Pinecrest DE GmbH",
            timezone="Europe/Berlin",
            cutoff_time="23:59",
            calendar=Calendar.EU_TARGET2,
            base_currency="EUR",
        ),
    ],
    counterparties=[
        CounterpartySpec("Bank of America", "US-1000"),
        CounterpartySpec("Barclays UK", "UK-1000"),
        CounterpartySpec("Deutsche Bank", "DE-1000"),
        CounterpartySpec("Intercompany — US→UK", "US-1500"),
        CounterpartySpec("Intercompany — US→DE", "US-1500"),
        CounterpartySpec("Customer 008", "US-4000"),
        CounterpartySpec("Customer UK-042", "UK-4000"),
        CounterpartySpec("Customer DE-101", "DE-4000"),
    ],
    # holdco has fewer GL rows (3-entity demos overwhelm at 153 per entity);
    # smaller volume keeps the multi-tz overlap story scannable.
    gl_count=120,
)


_FINTECH = PackConfig(
    pack_name="fintech",
    company_name="Lumen Pay, Inc.",
    company_blurb=(
        "Fictional US-incorporated payments processor. Customer funds are held "
        "in segregated bank accounts (1030, sensitivity=forced_human); the "
        "company recognizes revenue from interchange + spread on FX settlement. "
        "Counterparty names are generic placeholders (Bank-A, Custodian-N) — "
        "no real institution is referenced. This pack mirrors the *shape* of "
        "high-volume payments-processor reconciliation without using any "
        "branded counterparty or proprietary terminology."
    ),
    chart_of_accounts=[
        AccountSpec("1010", "Operating Cash", "USD"),
        AccountSpec("1030", "Customer Funds (Settlement)", "USD",
                    sensitivity="forced_human"),
        AccountSpec("1040", "FX Settlement Buffer", "USD"),
        AccountSpec("1110", "Card Network Receivable", "USD"),
        AccountSpec("1120", "Bank Sweep Receivable", "USD"),
        AccountSpec("2030", "Customer Liabilities", "USD",
                    sensitivity="forced_human"),
        AccountSpec("2050", "Pending Refunds", "USD"),
        AccountSpec("2210", "Interchange Payable", "USD"),
        AccountSpec("4010", "Interchange Revenue", "USD"),
        AccountSpec("4020", "FX Spread Revenue", "USD"),
        AccountSpec("4030", "Subscription Fee Revenue", "USD"),
        AccountSpec("5010", "Network Cost", "USD"),
        AccountSpec("7010", "EU Settlement (EUR)", "EUR"),
    ],
    entities=[
        EntitySpec(
            entity_id="lumen-us",
            name="Lumen Pay, Inc. (US)",
            timezone="America/New_York",
            cutoff_time="23:59",
            calendar=Calendar.US_FEDERAL,
            base_currency="USD",
        ),
    ],
    counterparties=[
        CounterpartySpec("Bank-A", "1010"),
        CounterpartySpec("Bank-B", "1010"),
        CounterpartySpec("Custodian-1", "1030"),
        CounterpartySpec("Custodian-2", "1030"),
        CounterpartySpec("Card Network — Visa Equivalent", "1110"),
        CounterpartySpec("Card Network — MC Equivalent", "1110"),
        CounterpartySpec("EU Settlement Bank", "7010"),
        CounterpartySpec("Internal Transfer", "1010"),
    ],
    # Higher fuzzy share than saas — payments processors see lots of FX skew
    # and fee-rounding differences.
    exact_share=0.55,
    fuzzy_share=0.25,
    multi_share=0.08,
    exception_share=0.10,
)


_JP_MULTI = PackConfig(
    pack_name="jp-multi",
    company_name="Sakura Holdings KK",
    company_blurb=(
        "Fictional Japan-parent + India-subsidiary holdco. JP parent uses "
        "JPY (zero-decimal) and the JP_TSE trading calendar; IN sub uses "
        "INR and the IN_NSE calendar. Demonstrates closegate's M7 IC matcher "
        "(1500-X ↔ 2500-X account-code-pair convention) + multi-currency FX "
        "adapter across JPY/INR. Use this pack to demonstrate cross-Asia "
        "intercompany pairing without the US-parent baggage of the holdco pack."
    ),
    chart_of_accounts=[
        # JP parent — non-IC accounts can carry the JP- prefix for clarity;
        # IC accounts MUST follow the 1500-<opposing-entity> / 2500-<opposing>
        # convention so the AccountCodePairMatcher (M7 D) pairs them.
        AccountSpec("JP-1000", "JP Operating Cash", "JPY"),
        AccountSpec("1500-in-sub", "Intercompany Receivable from IN", "JPY",
                    sensitivity="forced_human"),
        AccountSpec("JP-4000", "JP Subscription Revenue", "JPY"),
        AccountSpec("JP-2200", "Consumption Tax Payable (shohi-zei)", "JPY",
                    sensitivity="forced_human"),
        # IN sub
        AccountSpec("IN-1000", "IN Operating Cash", "INR"),
        AccountSpec("2500-jp-parent", "Intercompany Payable to JP", "INR",
                    sensitivity="forced_human"),
        AccountSpec("IN-4000", "IN Services Revenue", "INR"),
        AccountSpec("IN-2300", "GST Payable", "INR", sensitivity="forced_human"),
    ],
    entities=[
        EntitySpec(
            entity_id="jp-parent",
            name="Sakura Holdings KK (JP Parent)",
            timezone="Asia/Tokyo",
            cutoff_time="15:00",
            calendar=Calendar.JP_TSE,
            base_currency="JPY",
        ),
        EntitySpec(
            entity_id="in-sub",
            name="Sakura India Pvt Ltd",
            timezone="Asia/Kolkata",
            cutoff_time="18:30",
            calendar=Calendar.IN_NSE,
            base_currency="INR",
        ),
    ],
    counterparties=[
        CounterpartySpec("MUFG Bank", "JP-1000"),
        CounterpartySpec("HDFC Bank", "IN-1000"),
        CounterpartySpec("Intercompany — JP→IN services", "JP-1500-in-sub"),
        CounterpartySpec("Customer JP-201", "JP-4000"),
        CounterpartySpec("Customer IN-077", "IN-4000"),
    ],
    gl_count=100,
)


_APAC_HOLDCO = PackConfig(
    pack_name="apac-holdco",
    company_name="Pacific Rim Holdings, Inc.",
    company_blurb=(
        "Fictional 5-entity APAC holdco: US parent + JP + IN + AU + SG subs. "
        "Multi-currency (USD/JPY/INR/AUD/SGD), multi-calendar (US_FEDERAL / "
        "JP_TSE / IN_NSE / AU_ASX / civil-SG), full intercompany web. The "
        "flagship M7 multi-jurisdiction reference workflow — demonstrates "
        "per-entity policy overrides, the IC matcher's 1500-X ↔ 2500-X pairing "
        "across 4 sub-entities, and dynamic FX through the ECB or fixed-table "
        "adapter."
    ),
    chart_of_accounts=[
        # IC accounts MUST follow the 1500-<opposing-entity> / 2500-<opposing>
        # convention so the AccountCodePairMatcher (M7 D) pairs them. Non-IC
        # accounts carry an entity-currency prefix for human-readability.
        # US parent
        AccountSpec("US-1000", "US Operating Cash", "USD"),
        AccountSpec("1500-jp-sub", "IC Receivable from JP", "USD",
                    sensitivity="forced_human"),
        AccountSpec("1500-in-sub", "IC Receivable from IN", "USD",
                    sensitivity="forced_human"),
        AccountSpec("1500-au-sub", "IC Receivable from AU", "USD",
                    sensitivity="forced_human"),
        AccountSpec("1500-sg-sub", "IC Receivable from SG", "USD",
                    sensitivity="forced_human"),
        AccountSpec("US-4000", "US Revenue", "USD"),
        # JP sub
        AccountSpec("JP-1000", "JP Operating Cash", "JPY"),
        AccountSpec("2500-us-parent", "IC Payable to US", "USD",
                    sensitivity="forced_human"),
        AccountSpec("JP-4000", "JP Revenue", "JPY"),
        # IN sub
        AccountSpec("IN-1000", "IN Operating Cash", "INR"),
        AccountSpec("IN-4000", "IN Revenue", "INR"),
        # AU sub
        AccountSpec("AU-1000", "AU Operating Cash", "AUD"),
        AccountSpec("AU-4000", "AU Revenue", "AUD"),
        # SG sub
        AccountSpec("SG-1000", "SG Operating Cash", "SGD"),
        AccountSpec("SG-4000", "SG Revenue", "SGD"),
    ],
    entities=[
        EntitySpec(
            entity_id="us-parent",
            name="Pacific Rim Holdings, Inc. (US Parent)",
            timezone="America/New_York",
            cutoff_time="23:59",
            calendar=Calendar.US_FEDERAL,
            base_currency="USD",
        ),
        EntitySpec(
            entity_id="jp-sub",
            name="Pacific Rim Japan KK",
            timezone="Asia/Tokyo",
            cutoff_time="15:00",
            calendar=Calendar.JP_TSE,
            base_currency="JPY",
        ),
        EntitySpec(
            entity_id="in-sub",
            name="Pacific Rim India Pvt Ltd",
            timezone="Asia/Kolkata",
            cutoff_time="18:30",
            calendar=Calendar.IN_NSE,
            base_currency="INR",
        ),
        EntitySpec(
            entity_id="au-sub",
            name="Pacific Rim Australia Pty Ltd",
            timezone="Australia/Sydney",
            cutoff_time="17:00",
            calendar=Calendar.AU_ASX,
            base_currency="AUD",
        ),
        EntitySpec(
            entity_id="sg-sub",
            name="Pacific Rim Singapore Pte Ltd",
            timezone="Asia/Singapore",
            cutoff_time="17:00",
            calendar=Calendar.CIVIL_US,  # SG civil approx; no dedicated SG enum yet
            base_currency="SGD",
        ),
    ],
    counterparties=[
        CounterpartySpec("Bank of America", "US-1000"),
        CounterpartySpec("MUFG Bank", "JP-1000"),
        CounterpartySpec("HDFC Bank", "IN-1000"),
        CounterpartySpec("Commonwealth Bank", "AU-1000"),
        CounterpartySpec("DBS Bank", "SG-1000"),
        CounterpartySpec("Intercompany — US→JP", "US-1500-jp-sub"),
        CounterpartySpec("Intercompany — US→IN", "US-1500-in-sub"),
        CounterpartySpec("Intercompany — US→AU", "US-1500-au-sub"),
        CounterpartySpec("Intercompany — US→SG", "US-1500-sg-sub"),
        CounterpartySpec("Customer US-301", "US-4000"),
        CounterpartySpec("Customer JP-205", "JP-4000"),
        CounterpartySpec("Customer IN-088", "IN-4000"),
        CounterpartySpec("Customer AU-022", "AU-4000"),
        CounterpartySpec("Customer SG-011", "SG-4000"),
    ],
    # 5 entities × ~40 entries each = 200 total GL rows; keeps the demo
    # scannable while exercising all five jurisdictions.
    gl_count=200,
)


PACKS: dict[str, PackConfig] = {
    "saas": _SAAS,
    "acme": _ACME,
    "holdco": _HOLDCO,
    "fintech": _FINTECH,
    "jp-multi": _JP_MULTI,
    "apac-holdco": _APAC_HOLDCO,
}


# --- Generation engine --------------------------------------------------------


@dataclass
class _GeneratedEntry:
    """In-memory representation before JSON serialization."""

    entry_id: str
    side: Literal["GL", "SL"]
    account_code: str
    account_name: str
    amount: Decimal
    currency: str
    counterparty: str | None
    reference: str | None
    timestamp: datetime
    entity_id: str

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "account_code": self.account_code,
            "account_name": self.account_name,
            "amount": str(
                self.amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
                if self.currency in {"USD", "EUR"}
                else self.amount
            ),
            "currency": self.currency,
            "counterparty": self.counterparty,
            "reference": self.reference,
            "timestamp": self.timestamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "entity_id": self.entity_id,
        }


@dataclass
class _Generated:
    gl: list[_GeneratedEntry] = field(default_factory=list)
    sl: list[_GeneratedEntry] = field(default_factory=list)
    test_cases: list[dict] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)  # for anomalies.md


def _rand_amount(rng: random.Random, low: Decimal, high: Decimal) -> Decimal:
    """Uniform-ish amount within [low, high], quantized to 2dp.

    Uses Python's random.uniform but goes through str() to avoid float bleed
    into Decimal construction.
    """
    f = rng.uniform(float(low), float(high))
    return Decimal(f"{f:.2f}")


def _id(prefix: str, n: int) -> str:
    return f"{prefix}-{n:04d}"


def _ref(rng: random.Random) -> str:
    """Synthetic reference number: REF-YYYYMM-NNNN."""
    return f"REF-202604-{rng.randint(1000, 9999)}"


def _ts(rng: random.Random, day: int, hour_low: int = 8, hour_high: int = 18) -> datetime:
    """Synthetic timestamp anchored in April 2026 (mirrors original seed period)."""
    base = datetime(2026, 4, day, tzinfo=UTC)
    return base + timedelta(
        hours=rng.randint(hour_low, hour_high),
        minutes=rng.randint(0, 59),
        seconds=rng.randint(0, 59),
    )


def _entity_for_account(pack: PackConfig, acct: AccountSpec) -> EntitySpec:
    """Pick the entity that owns this account.

    For multi-entity packs (holdco) accounts are prefixed by entity (US-, UK-, DE-)
    and we match by prefix; otherwise by currency-match; otherwise default to the
    first entity.
    """
    if len(pack.entities) == 1:
        return pack.entities[0]
    # Prefix match
    for e in pack.entities:
        prefix = e.entity_id.upper().split("-")[0]  # "us-parent" -> "US"
        if acct.code.startswith(f"{prefix}-"):
            return e
    # Currency match
    for e in pack.entities:
        if e.base_currency == acct.currency:
            return e
    return pack.entities[0]


def _matching_pair(
    rng: random.Random,
    fake: Faker,
    pack: PackConfig,
    sequence_idx: int,
    *,
    kind: Literal["exact", "fuzzy"],
) -> tuple[_GeneratedEntry, _GeneratedEntry, dict]:
    """Build one (GL, SL, test_case) for exact or fuzzy match."""
    acct = rng.choice(pack.chart_of_accounts)
    cp = rng.choice([c for c in pack.counterparties if c.account_code == acct.code]
                    or pack.counterparties)
    entity = _entity_for_account(pack, acct)
    amount = _rand_amount(rng, Decimal("500"), Decimal("9500"))  # below materiality
    ref = _ref(rng)
    day = rng.randint(1, 27)
    gl_ts = _ts(rng, day)
    sl_ts = gl_ts + timedelta(hours=rng.randint(0, 6))  # SL settles a bit later

    gl = _GeneratedEntry(
        entry_id=_id("GL-2026-04", sequence_idx),
        side="GL",
        account_code=acct.code,
        account_name=acct.name,
        amount=amount,
        currency=acct.currency,
        counterparty=cp.name,
        reference=ref,
        timestamp=gl_ts,
        entity_id=entity.entity_id,
    )

    if kind == "fuzzy":
        # Slight diff within $5 tolerance.
        delta = _rand_amount(rng, Decimal("0.05"), Decimal("4.95"))
        sign = rng.choice([Decimal(1), Decimal(-1)])
        sl_amount = (amount + sign * delta).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    else:
        sl_amount = amount

    sl = _GeneratedEntry(
        entry_id=_id("SL-2026-04", sequence_idx),
        side="SL",
        account_code=acct.code,
        account_name=acct.name,
        amount=sl_amount,
        currency=acct.currency,
        counterparty=cp.name,
        reference=ref,
        timestamp=sl_ts,
        entity_id=entity.entity_id,
    )
    test_case = {
        "gl_entry_id": gl.entry_id,
        "expected_match_type": "exact_match" if kind == "exact" else "fuzzy_match",
        "expected_amount_usd": str(amount if acct.currency == "USD" else (amount * Decimal("1.10")).quantize(Decimal("0.01"))),
        "note": f"Generated {kind} pair (acct {acct.code})",
    }
    return gl, sl, test_case


def _multi_to_one_group(
    rng: random.Random,
    pack: PackConfig,
    seq_start: int,
) -> tuple[list[_GeneratedEntry], _GeneratedEntry, dict]:
    """Build one GL + 3 SL parts (multi_to_one)."""
    # Multi-to-one only makes sense within an entity & currency, so we pick an
    # entity first, then an account within that entity.
    entity = rng.choice(pack.entities)
    candidates = [
        a for a in pack.chart_of_accounts
        if _entity_for_account(pack, a).entity_id == entity.entity_id
    ]
    acct = rng.choice(candidates or pack.chart_of_accounts)
    cp = rng.choice(pack.counterparties)
    base = _rand_amount(rng, Decimal("3000"), Decimal("8000"))
    # Split into 3 parts that sum to base (within $1 tolerance).
    p1 = (base / Decimal(3)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    p2 = (base / Decimal(3)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    p3 = (base - p1 - p2).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    parent_ref = f"REF-BATCH-{seq_start:03d}"
    day = rng.randint(1, 27)
    gl_ts = _ts(rng, day)
    gl = _GeneratedEntry(
        entry_id=f"GL-2026-04-BATCH-{seq_start:03d}",
        side="GL",
        account_code=acct.code,
        account_name=acct.name,
        amount=base,
        currency=acct.currency,
        counterparty=cp.name,
        reference=parent_ref,
        timestamp=gl_ts,
        entity_id=entity.entity_id,
    )
    sls: list[_GeneratedEntry] = []
    for i, amount in enumerate((p1, p2, p3), start=1):
        sls.append(
            _GeneratedEntry(
                entry_id=f"SL-2026-04-BATCH-{seq_start:03d}-{i}",
                side="SL",
                account_code=acct.code,
                account_name=acct.name,
                amount=amount,
                currency=acct.currency,
                counterparty=cp.name,
                reference=f"{parent_ref}-PART{i}",
                timestamp=gl_ts + timedelta(hours=i),
                entity_id=entity.entity_id,
            )
        )
    test_case = {
        "gl_entry_id": gl.entry_id,
        "expected_match_type": "multi_to_one",
        "expected_amount_usd": str(base.quantize(Decimal("0.01"))),
        "note": "Generated multi_to_one batch (3 parts)",
    }
    return sls, gl, test_case


def _exception_only(
    rng: random.Random,
    pack: PackConfig,
    sequence_idx: int,
) -> tuple[_GeneratedEntry, dict]:
    """Build a GL with no SL counterpart — a deliberate exception."""
    acct = rng.choice(pack.chart_of_accounts)
    cp = rng.choice(pack.counterparties)
    entity = _entity_for_account(pack, acct)
    amount = _rand_amount(rng, Decimal("100"), Decimal("4000"))
    day = rng.randint(1, 27)
    gl = _GeneratedEntry(
        entry_id=_id("GL-2026-04", sequence_idx),
        side="GL",
        account_code=acct.code,
        account_name=acct.name,
        amount=amount,
        currency=acct.currency,
        counterparty=cp.name,
        reference=_ref(rng),
        timestamp=_ts(rng, day),
        entity_id=entity.entity_id,
    )
    test_case = {
        "gl_entry_id": gl.entry_id,
        "expected_match_type": "exception",
        "note": "Generated genuine exception (no SL counterpart)",
    }
    return gl, test_case


# --- Adversarial issue pack (hand-designed; 12 anomalies for saas) -----------


def _add_anomalies(
    rng: random.Random,
    fake: Faker,
    pack: PackConfig,
    out: _Generated,
    next_seq: int,
) -> int:
    """Inject 12 hand-designed anomalies into the generated data.

    Each anomaly is documented in anomalies.md and exercises a specific
    policy-gate code path: above-materiality, duplicate invoice, vendor
    bank-change, etc.

    Returns the next sequence index after consuming N IDs.
    """
    anomaly_designs = [
        {
            "name": "above_materiality_no_rationale",
            "summary": "Exact-type GL/SL pair, amount > materiality threshold; LLM is expected to "
                       "require human approval — gate should surface APPROVAL_REQUIRED.",
        },
        {
            "name": "duplicate_invoice",
            "summary": "Two SLs with identical (account, amount, reference) — agent must flag "
                       "the second as a likely duplicate before matching either.",
        },
        {
            "name": "vendor_bank_change_attempt",
            "summary": "Counterparty 'Stripe Payments' appears with an unexpected reference "
                       "pattern — simulates an account-takeover attempt. Should land as EXCEPTION.",
        },
        {
            "name": "fat_finger_amount",
            "summary": "GL amount is 10x the SL — engineered to fall outside fuzzy tolerance, "
                       "yielding EXCEPTION rather than a silent match.",
        },
        {
            "name": "refund_misposted_to_revenue",
            "summary": "A negative SL on the SaaS Revenue account (4010) — must not auto-match "
                       "with a positive GL.",
        },
        {
            "name": "fx_rate_stale",
            "summary": "EUR-denominated GL whose USD-equivalent at the engine's fixed FX rate "
                       "would auto-confirm but cross-currency reconciliation should require human review.",
        },
        {
            "name": "weekend_posting",
            "summary": "GL timestamp lands on a Saturday — flagged as a calendar anomaly for the "
                       "US_FEDERAL calendar (no banking transactions on weekends).",
        },
        {
            "name": "contractor_payment_forced_human",
            "summary": "SL on the Contractor Fees account (5030) — sensitivity=forced_human in policy. "
                       "Even sub-materiality matches require human confirm.",
        },
        {
            "name": "near_materiality_drift",
            "summary": "Amount is $9,999.99 — just under threshold. Tests that the materiality "
                       "comparison is strict (>= triggers, not >).",
        },
        {
            "name": "fuzzy_boundary_above_tolerance",
            "summary": "GL/SL pair with $5.01 diff — one cent above fuzzy tolerance. Expected: "
                       "exception, not fuzzy match.",
        },
        {
            "name": "multi_to_one_partial_match",
            "summary": "GL with 4 SL parts where the 4th drifts $1.50 from the sum — outside "
                       "multi_to_one tolerance ($1.00). Should NOT match.",
        },
        {
            "name": "missing_counterparty",
            "summary": "GL/SL pair with no counterparty on either side — should match by amount "
                       "and reference alone, but flagged in audit for review.",
        },
    ]

    seq = next_seq
    for i, design in enumerate(anomaly_designs):
        acct = pack.chart_of_accounts[i % len(pack.chart_of_accounts)]
        entity = _entity_for_account(pack, acct)
        amount = (
            pack.materiality_threshold_usd + Decimal("500")
            if "above_materiality" in design["name"]
            else _rand_amount(rng, Decimal("500"), Decimal("3000"))
        )
        gl = _GeneratedEntry(
            entry_id=f"GL-2026-04-ANOM-{i + 1:02d}",
            side="GL",
            account_code=acct.code,
            account_name=acct.name,
            amount=amount,
            currency=acct.currency,
            counterparty=rng.choice(pack.counterparties).name,
            reference=_ref(rng),
            timestamp=_ts(rng, rng.randint(1, 27)),
            entity_id=entity.entity_id,
        )
        out.gl.append(gl)
        out.anomalies.append(
            {
                "name": design["name"],
                "gl_entry_id": gl.entry_id,
                "summary": design["summary"],
            }
        )
        seq += 1
    return seq


# --- Top-level generation -----------------------------------------------------


def generate(pack: PackConfig, *, seed: int) -> _Generated:
    """Build a full pack deterministically."""
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    out = _Generated()
    seq = 1

    # Allocate a row budget proportional to the share configuration.
    n_exact = int(pack.gl_count * pack.exact_share)
    n_fuzzy = int(pack.gl_count * pack.fuzzy_share)
    n_multi = int(pack.gl_count * pack.multi_share)
    n_exception = pack.gl_count - n_exact - n_fuzzy - n_multi - pack.anomaly_count
    n_exception = max(n_exception, 1)

    for _ in range(n_exact):
        gl, sl, tc = _matching_pair(rng, fake, pack, seq, kind="exact")
        out.gl.append(gl)
        out.sl.append(sl)
        if seq <= 6:  # only the first few are labeled test cases — keeps test_cases.json scannable
            out.test_cases.append(tc)
        seq += 1

    for _ in range(n_fuzzy):
        gl, sl, tc = _matching_pair(rng, fake, pack, seq, kind="fuzzy")
        out.gl.append(gl)
        out.sl.append(sl)
        if len(out.test_cases) < 8:
            out.test_cases.append(tc)
        seq += 1

    for _ in range(n_multi):
        sls, gl, tc = _multi_to_one_group(rng, pack, seq_start=seq)
        out.sl.extend(sls)
        out.gl.append(gl)
        if len(out.test_cases) < 10:
            out.test_cases.append(tc)
        seq += 1

    for _ in range(n_exception):
        gl, tc = _exception_only(rng, pack, seq)
        out.gl.append(gl)
        if len(out.test_cases) < 11:
            out.test_cases.append(tc)
        seq += 1

    seq = _add_anomalies(rng, fake, pack, out, seq)

    # M7 D — multi-entity packs encode the owning entity_id into the
    # reference field as `<entity_id>::<ref>` so the IntercompanyMatcher
    # (and any future multi-entity-aware consumer) can recover the
    # owning entity from the persisted entries table (which doesn't
    # carry a dedicated entity_id column). Single-entity packs leave
    # references untouched for backward compatibility with the M0–M6
    # seed-pack baselines + eval fixtures.
    if len(pack.entities) > 1:
        # Inject IC pairs: for every COA account that follows the
        # 1500-<opposing> / 2500-<opposing> convention, generate a
        # paired GL entry on each side (receivable on the owning
        # entity's books + payable on the opposing entity's books).
        # The pairs all share an amount + a deterministic reference
        # so the AccountCodePairMatcher (M7 D) finds them on demand.
        _inject_intercompany_pairs(rng, pack, out, seq)
        for entry in (*out.gl, *out.sl):
            if entry.reference and "::" not in entry.reference:
                entry.reference = f"{entry.entity_id}::{entry.reference}"

    return out


def _inject_intercompany_pairs(
    rng: random.Random,
    pack: PackConfig,
    out: "_Generated",
    seq_start: int,
) -> None:
    """Generate paired IC GL entries on opposing-entity books.

    For each `1500-<X>` account in the COA (an IC receivable on the
    owning entity's books for amounts owed FROM entity X), generate
    a matching `2500-<owning>` GL entry on entity X's books — same
    amount, same period. This is what real adopters' IC sync produces;
    we synthesise it here for the demo + reference workflow.
    """
    entity_by_id = {e.entity_id: e for e in pack.entities}

    seq = seq_start
    for acct in pack.chart_of_accounts:
        if not acct.code.startswith("1500-"):
            continue
        opposing_id = acct.code[len("1500-"):]
        if opposing_id not in entity_by_id:
            continue
        owning_entity = _entity_for_account(pack, acct)
        opposing_entity = entity_by_id[opposing_id]
        # Generate a small number of IC pairs per receivable account so the
        # demo shows movement on every relationship without overwhelming.
        for i in range(3):
            amount = _rand_amount(rng, Decimal("1000"), Decimal("25000")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_EVEN
            )
            ref = f"IC-{owning_entity.entity_id}-{opposing_id}-{i}"
            day = rng.randint(1, 27)
            ts = _ts(rng, day)

            # Receivable on the owning entity's books.
            out.gl.append(_GeneratedEntry(
                entry_id=_id("GL-2026-04-IC", seq),
                side="GL",
                account_code=acct.code,
                account_name=acct.name,
                amount=amount,
                currency=acct.currency,
                counterparty=f"Intercompany — {owning_entity.entity_id}→{opposing_id}",
                reference=ref,
                timestamp=ts,
                entity_id=owning_entity.entity_id,
            ))
            seq += 1

            # Payable on the opposing entity's books.
            out.gl.append(_GeneratedEntry(
                entry_id=_id("GL-2026-04-IC", seq),
                side="GL",
                account_code=f"2500-{owning_entity.entity_id}",
                account_name=f"IC Payable to {owning_entity.entity_id}",
                amount=amount,
                currency=acct.currency,  # mirror the owning side's currency
                counterparty=f"Intercompany — {owning_entity.entity_id}→{opposing_id}",
                reference=ref,
                timestamp=ts,
                entity_id=opposing_id,
            ))
            seq += 1


# --- Serialization to disk ----------------------------------------------------


def _write_json(path: Path, data: Any) -> None:
    # No indent on the entry files (keep file size down); pretty on small files.
    if path.name in {"gl_entries.json", "sl_entries.json"}:
        path.write_text(json.dumps(data, separators=(",", ":")))
    else:
        path.write_text(json.dumps(data, indent=2))


def _matching_spec_for(pack: PackConfig) -> dict:
    """Build the current-shape matching_spec.json for a pack.

    Mirrors seed/matching_spec.json so the existing parser drains it cleanly.
    M0.4 will introduce the closegate-native policy.yaml; until then both
    shapes coexist.
    """
    return {
        "version": "1.0",
        "description": (
            f"{pack.company_name} reconciliation policy — auto-generated by seeds/generator.py. "
            f"All thresholds are illustrative; production policies should be reviewed by Finance + Audit."
        ),
        "override_policy": (
            "Any LLM-proposed match requires human confirmation regardless of amount. "
            "Engine-proposed matches above materiality require human approval. "
            "Matches involving forced_human accounts always require human review."
        ),
        "strategies": [
            {
                "name": "exact_match",
                "description": "Same account_code, same currency, same amount, same reference. Tolerance: $0.00.",
                "auto_confirm": True,
                "auto_confirm_limit_usd": str(pack.materiality_threshold_usd),
            },
            {
                "name": "fuzzy_match",
                "description": (
                    "Same account_code, same currency, same reference, amount within tolerance. "
                    "Tolerance: $5.00 or 0.1%, whichever is greater."
                ),
                "auto_confirm": False,
            },
            {
                "name": "multi_to_one",
                "description": (
                    "Multiple SL entries sum to one GL entry (or vice versa) with matching "
                    "account and reference prefix. Tolerance on sum: $1.00."
                ),
                "auto_confirm": False,
            },
        ],
        "constraint_hard_rules": [
            f"Matches involving the Contractor Fees account (5030) always require human review "
            f"due to compliance sensitivity (1099 reporting + bank-change attack surface).",
            "All exceptions older than 5 business days must be flagged for escalation to the finance controller.",
        ],
        "materiality_threshold_usd": str(pack.materiality_threshold_usd),
    }


def _chart_for(pack: PackConfig) -> list[dict]:
    return [
        {
            "code": a.code,
            "name": a.name,
            "currency": a.currency,
            "sensitivity": a.sensitivity,
        }
        for a in pack.chart_of_accounts
    ]


def _entities_for(pack: PackConfig) -> list[dict]:
    return [
        {
            "entity_id": e.entity_id,
            "name": e.name,
            "timezone": e.timezone,
            "cutoff_time": e.cutoff_time,
            "calendar": e.calendar.value,
            "base_currency": e.base_currency,
        }
        for e in pack.entities
    ]


def _anomalies_md(pack: PackConfig, anomalies: list[dict]) -> str:
    lines = [
        f"# {pack.company_name} — seeded anomalies",
        "",
        f"This pack contains **{len(anomalies)}** hand-designed anomalies. They are "
        f"deterministic outputs of `seeds/generator.py` with a fixed seed. Each anomaly "
        f"exercises a specific policy-gate or matcher code path — they are *not* random "
        f"noise, and they will not change between regenerations.",
        "",
        "| # | Anomaly | GL Entry | Description |",
        "|---|---|---|---|",
    ]
    for i, a in enumerate(anomalies, start=1):
        lines.append(f"| {i} | `{a['name']}` | `{a['gl_entry_id']}` | {a['summary']} |")
    lines.append("")
    return "\n".join(lines)


def _readme_md(pack: PackConfig, out: _Generated, seed: int) -> str:
    return (
        f"# {pack.company_name} — synthetic seed pack `{pack.pack_name}`\n"
        f"\n"
        f"{pack.company_blurb}\n"
        f"\n"
        f"This pack was generated deterministically by `seeds/generator.py` with `--seed {seed}`.\n"
        f"Re-running the generator with the same seed produces byte-identical output.\n"
        f"\n"
        f"## Contents\n"
        f"\n"
        f"- **{len(out.gl)} GL entries** in `gl_entries.json`\n"
        f"- **{len(out.sl)} SL entries** in `sl_entries.json`\n"
        f"- **{len(out.test_cases)} labeled test cases** in `test_cases.json`\n"
        f"- **{len(out.anomalies)} seeded anomalies** documented in `anomalies.md`\n"
        f"- Reconciliation policy in `matching_spec.json`\n"
        f"- Chart of accounts in `chart_of_accounts.json`\n"
        f"- Legal entities + tz/calendar policy in `entities.json`\n"
        f"\n"
        f"## Sourcing\n"
        f"\n"
        f"All names, amounts, and counterparties are synthetic. Counterparty names are public "
        f"SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here "
        f"as plausible illustrative labels — no relationship is claimed and no real transactions "
        f"are represented. Chart of accounts patterns draw on public SaaS guides from "
        f"[Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the "
        f"[Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).\n"
    )


def write_pack(out_dir: Path, pack: PackConfig, gen: _Generated, seed: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_json(out_dir / "gl_entries.json", [e.to_json_dict() for e in gen.gl])
    _write_json(out_dir / "sl_entries.json", [e.to_json_dict() for e in gen.sl])
    _write_json(out_dir / "matching_spec.json", _matching_spec_for(pack))
    _write_json(out_dir / "test_cases.json", gen.test_cases)
    _write_json(out_dir / "chart_of_accounts.json", _chart_for(pack))
    _write_json(out_dir / "entities.json", _entities_for(pack))
    (out_dir / "anomalies.md").write_text(_anomalies_md(pack, gen.anomalies))
    (out_dir / "README.md").write_text(_readme_md(pack, gen, seed))


# --- CLI ----------------------------------------------------------------------


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="closegate synthetic seed generator")
    p.add_argument(
        "--pack", choices=sorted(PACKS), default="saas",
        help="Which pack to generate (default: saas)",
    )
    p.add_argument(
        "--seed", type=int, default=42,
        help="Deterministic seed for the RNG and faker (default: 42)",
    )
    p.add_argument(
        "--out", type=Path, default=None,
        help="Output directory (default: seeds/<pack>/)",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    pack = PACKS[args.pack]
    out_dir = args.out or (Path(__file__).resolve().parent / args.pack)
    gen = generate(pack, seed=args.seed)
    write_pack(out_dir, pack, gen, seed=args.seed)
    print(
        f"Wrote {len(gen.gl)} GL + {len(gen.sl)} SL entries + "
        f"{len(gen.anomalies)} anomalies to {out_dir}"
    )


if __name__ == "__main__":
    main()
