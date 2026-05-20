"""Currency registry: ISO 4217 fiat + extended crypto.

ISO 4217 is the authoritative source for fiat exponents (USD=2, JPY=0, KWD=3,
etc.). Crypto currencies are exchange convention only and are kept in a
separate registry that users can extend.

Use `register_currency(code, exponent, ...)` to add a non-ISO-4217 currency.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CurrencySpec:
    """Per-currency precision + display metadata.

    `exponent` is the number of decimal places used in the minor unit
    (USD=2 means $1.00 has 2 decimals; JPY=0 means ¥1 has 0; KWD=3; ETH=18).

    `kind` is informational: 'fiat' or 'crypto'. Crypto currencies are not
    in ISO 4217 and live in a separate registry.
    """

    code: str
    exponent: int
    kind: str  # 'fiat' or 'crypto'
    name: str

    def __post_init__(self) -> None:
        if self.exponent < 0:
            raise ValueError(f"Currency exponent must be >= 0, got {self.exponent} for {self.code}")
        if len(self.code) < 3 or len(self.code) > 5:
            raise ValueError(f"Currency code must be 3–5 chars, got {self.code!r}")


# A pragmatic subset of ISO 4217 most commonly seen in US finance + globals.
# This is not the full table — extend via register_currency() as needed, or
# load the full machine-readable list from datahub.io / iso.org at startup.
_ISO_4217: dict[str, CurrencySpec] = {
    spec.code: spec
    for spec in [
        CurrencySpec("USD", 2, "fiat", "US Dollar"),
        CurrencySpec("EUR", 2, "fiat", "Euro"),
        CurrencySpec("GBP", 2, "fiat", "Pound Sterling"),
        CurrencySpec("JPY", 0, "fiat", "Japanese Yen"),
        CurrencySpec("CAD", 2, "fiat", "Canadian Dollar"),
        CurrencySpec("AUD", 2, "fiat", "Australian Dollar"),
        CurrencySpec("CHF", 2, "fiat", "Swiss Franc"),
        CurrencySpec("SGD", 2, "fiat", "Singapore Dollar"),
        CurrencySpec("HKD", 2, "fiat", "Hong Kong Dollar"),
        CurrencySpec("INR", 2, "fiat", "Indian Rupee"),
        CurrencySpec("CNY", 2, "fiat", "Chinese Yuan"),
        CurrencySpec("MXN", 2, "fiat", "Mexican Peso"),
        CurrencySpec("BRL", 2, "fiat", "Brazilian Real"),
        CurrencySpec("KRW", 0, "fiat", "South Korean Won"),
        CurrencySpec("KWD", 3, "fiat", "Kuwaiti Dinar"),
        CurrencySpec("BHD", 3, "fiat", "Bahraini Dinar"),
        CurrencySpec("JOD", 3, "fiat", "Jordanian Dinar"),
    ]
}

# Crypto registry — exchange convention, not ISO. Users can extend.
_CRYPTO: dict[str, CurrencySpec] = {
    spec.code: spec
    for spec in [
        CurrencySpec("BTC", 8, "crypto", "Bitcoin"),
        CurrencySpec("ETH", 18, "crypto", "Ether"),
        CurrencySpec("USDC", 6, "crypto", "USD Coin"),
        CurrencySpec("USDT", 6, "crypto", "Tether"),
    ]
}

# User-extensible registry, seeded from both above.
_REGISTRY: dict[str, CurrencySpec] = {**_ISO_4217, **_CRYPTO}


def register_currency(
    code: str,
    exponent: int,
    *,
    kind: str = "fiat",
    name: str | None = None,
) -> CurrencySpec:
    """Register or override a currency at runtime.

    Returns the registered CurrencySpec. Idempotent: re-registering the same
    code with identical fields is fine; conflicting fields raise.
    """
    code = code.upper()
    spec = CurrencySpec(code=code, exponent=exponent, kind=kind, name=name or code)
    existing = _REGISTRY.get(code)
    if existing is not None and existing != spec:
        raise ValueError(
            f"Currency {code!r} already registered with different fields: "
            f"existing={existing}, new={spec}"
        )
    _REGISTRY[code] = spec
    return spec


def lookup(code: str) -> CurrencySpec:
    """Look up a currency by code. Raises KeyError on unknown."""
    spec = _REGISTRY.get(code.upper())
    if spec is None:
        raise KeyError(
            f"Unknown currency: {code!r}. "
            f"Register it via closegate_policy.money.register_currency() if it is non-standard."
        )
    return spec


def known_codes() -> set[str]:
    """All currently registered currency codes."""
    return set(_REGISTRY)
