"""Partial design factors and allowable strain limits.

Implements EN 13121-3:2008+A1:2010 clauses 7.2, 7.8.4 and 8.2:

    K = 2 * A1 * A2 * A3 * A4 * A5              (Eq 4)
    F = 2 * A1 * A2 * A3 * A4 * sqrt(A5)        (Eq 5, buckling)

with the Table 6 minima applied on top.  The square root in Eq 5 is drawn
as a radical in the source document (the plain-text extraction loses it);
it is also consistent with the stability load cases, which divide the
short-term load by sqrt(A5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import standards
from .laminate import fw_a5_row, major_reinforcement
from .models import TankSpec


@dataclass
class DesignFactors:
    a1: float
    a2: float
    a3: float
    a4: float
    a5_tension: float
    a5_flexural: float
    k_tension: float
    k_flexural: float
    f_buckling: float
    a5_row: str
    k_minimum: float
    f_minimum: float
    hdt_required_c: float
    hdt_actual_c: float
    hdt_passed: bool
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "a1": self.a1,
            "a2": self.a2,
            "a3": self.a3,
            "a4": self.a4,
            "a5_tension": self.a5_tension,
            "a5_flexural": self.a5_flexural,
            "k_tension": self.k_tension,
            "k_flexural": self.k_flexural,
            "f_buckling": self.f_buckling,
            "a5_row": self.a5_row,
            "k_minimum": self.k_minimum,
            "f_minimum": self.f_minimum,
            "hdt_required_c": self.hdt_required_c,
            "hdt_actual_c": self.hdt_actual_c,
            "hdt_passed": self.hdt_passed,
            "notes": self.notes,
        }


def hdt_requirement(design_temperature_c: float) -> float:
    """Minimum HDT of the cured resin system (7.2)."""
    if design_temperature_c <= 60.0:
        return design_temperature_c + standards.HDT_MARGIN_C
    return design_temperature_c + standards.HDT_MARGIN_HOT_C


def a3_factor(
    design_temperature_c: float, hdt_c: float, insulated: bool
) -> float:
    """Partial design factor A3 (7.8.4.5, Eq 6)."""
    if hdt_c <= 40.0:
        raise ValueError("HDT must be greater than 40 C to evaluate A3")
    if insulated:
        a3 = 1.0 + 0.4 * design_temperature_c / (hdt_c - 40.0)
    else:
        a3 = 1.0 + 0.4 * (design_temperature_c - 20.0) / (hdt_c - 40.0)
    return min(max(a3, 1.0), 1.4)


def a5_from_table(row: str, design_life_years: float, tension: bool) -> float:
    """Table 5 A5 value, with linear interpolation between 10 and 50 years."""
    if row not in standards.A5_TABLE:
        raise ValueError(f"unknown A5 row '{row}'")
    _, t10, t50, f10, f50 = standards.A5_TABLE[row]
    short, v10, v50 = (1.0, t10, t50) if tension else (1.0, f10, f50)
    if design_life_years <= 10.0:
        return max(v10, standards.A5_MIN) if design_life_years > 30.0 / 60.0 else short
    if design_life_years >= 50.0:
        return v50
    fraction = (design_life_years - 10.0) / 40.0
    return v10 + fraction * (v50 - v10)


def compute_design_factors(spec: TankSpec) -> DesignFactors:
    notes: list[str] = []
    used_resins = spec.used_resins()
    governing_hdt = min(resin.hdt_c for resin in used_resins)

    a1 = standards.A1_VALUES[spec.a1_basis]
    a2 = spec.chemical_factor_a2
    a3 = a3_factor(spec.design_temperature_c, governing_hdt, spec.insulated)
    a4 = standards.MAX_A4

    shell_layers = spec.section_layers("shell")
    row = major_reinforcement(shell_layers)
    if row == "SM":  # surface mat follows the CSM row of Table 5
        row = "CSM"
    if row == "FW":
        row = fw_a5_row(shell_layers)

    if spec.a5_source == "test":
        a5_tension = spec.a5_tension if spec.a5_tension is not None else standards.A5_MIN
        a5_flexural = spec.a5_flexural if spec.a5_flexural is not None else standards.A5_MIN
        a5_tension = max(a5_tension, standards.A5_MIN)
        a5_flexural = max(a5_flexural, standards.A5_MIN)
        if spec.a5_tension is None or spec.a5_flexural is None:
            notes.append(
                "A5 declared as test-derived but one or both values were missing; "
                "the minimum A5 = 1,2 was used for the missing value(s)."
            )
        minima = standards.TABLE6_MINIMUM[spec.design_method]
    else:
        a5_tension = a5_from_table(row, spec.design_life_years, tension=True)
        a5_flexural = a5_from_table(row, spec.design_life_years, tension=False)
        minima = standards.TABLE6_MINIMUM_A5_NOT_TESTED[spec.design_method]

    base = 2.0 * a1 * a2 * a3 * a4
    k_tension = max(base * a5_tension, minima["K"])
    k_flexural = max(base * a5_flexural, minima["K"])
    f_buckling = max(base * math.sqrt(a5_flexural), minima["F"])

    hdt_required = hdt_requirement(spec.design_temperature_c)
    hdt_passed = governing_hdt >= hdt_required
    if not hdt_passed:
        notes.append(
            f"Lowest resin HDT {governing_hdt:g} C is below the {hdt_required:g} C "
            "required by 7.2."
        )
    if row == "FW" or row.startswith("FW"):
        notes.append(
            "Filament wound layers outside 85-90 degrees are extrapolated by "
            "cos^2/sin^2 projection of Table 3 fibre-direction properties."
        )

    return DesignFactors(
        a1=a1,
        a2=a2,
        a3=a3,
        a4=a4,
        a5_tension=a5_tension,
        a5_flexural=a5_flexural,
        k_tension=k_tension,
        k_flexural=k_flexural,
        f_buckling=f_buckling,
        a5_row=row,
        k_minimum=minima["K"],
        f_minimum=minima["F"],
        hdt_required_c=hdt_required,
        hdt_actual_c=governing_hdt,
        hdt_passed=hdt_passed,
        notes=notes,
    )
