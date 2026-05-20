"""Domain error types."""

from __future__ import annotations


class ReconError(Exception):
    """Base for all engine errors."""


class PolicyViolation(ReconError):
    """A policy gate rejected an action."""

    def __init__(self, reason: str, rule_text: str = "", rule_source: str = ""):
        self.reason = reason
        self.rule_text = rule_text
        self.rule_source = rule_source
        super().__init__(f"{reason}: {rule_text}" if rule_text else reason)


class StateInvalid(PolicyViolation):
    pass


class SoDViolation(PolicyViolation):
    pass


class MaterialityBreach(PolicyViolation):
    pass


class MissingRationale(PolicyViolation):
    pass


class SpecDrift(ReconError):
    """matching_spec.json doesn't match the expected shape."""
