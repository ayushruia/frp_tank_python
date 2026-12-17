"""Helpers to build traceable validation check results."""

from __future__ import annotations

import math

from .models import CheckResult


def check(
    check_id: str,
    title: str,
    clause: str,
    actual: float,
    required: float,
    unit: str,
    section: str = "",
    details: str = "",
    greater_or_equal: bool = True,
    equation: str = "",
    advisory: bool = False,
) -> CheckResult:
    """Create a CheckResult with pass/fail and margin.

    ``greater_or_equal=True`` is used when the actual value must be at least
    the required value (strength, thickness…); ``False`` when it must not
    exceed it (applied load, strain, interaction expressions…).
    """
    if greater_or_equal:
        tolerance = 1e-9 * max(1.0, abs(required), abs(actual))
        passed = actual >= required - tolerance
        margin = (actual / required - 1.0) if required else math.inf
    else:
        tolerance = 1e-9 * max(1.0, abs(required), abs(actual))
        passed = actual <= required + tolerance
        margin = (required / actual - 1.0) if actual else math.inf
    return CheckResult(
        check_id=check_id,
        title=title,
        clause=clause,
        passed=passed,
        required=required,
        actual=actual,
        unit=unit,
        margin=margin,
        details=details,
        section=section,
        equation=equation,
        criterion="≥" if greater_or_equal else "≤",
        advisory=advisory,
    )
