"""Test config for closegate_policy.

Enables the decimal `FloatOperation` trap so any float-Decimal coercion
fails the test suite immediately. This is the lint that catches accidental
float bleed at the type-system level.
"""

from __future__ import annotations

import decimal


def pytest_configure(config) -> None:  # noqa: D401, ANN001
    decimal.getcontext().traps[decimal.FloatOperation] = True
