"""Rectangular tank design, EN 13121-3 clause 10.10.

The side walls are designed as rectangular flat panels under hydrostatic
loading (10.9.5.2, Eq 86, 89, 90) with the Table 10b coefficients, the
bottom as a fully supported flat base and an optional flat top cover as a
uniformly loaded panel (Table 10a).  Stiffening ribs (10.10.2) are not yet
designed automatically; the panel checks use the configured edge case A
(all edges built in).
"""

from __future__ import annotations

import math

from . import standards
from .checks import check
from .design import (
    DesignOutput,
    _liner_design_cap,
    _mass_per_m2,
    _resin_design_cap,
    _sequence_check,
    _symmetry_check,
)
from .design_factors import compute_design_factors
from .laminate import build_laminate
from .models import (
    SectionResult,
    TankSpec,
    populate_section_masses,
    weight_summary,
)
from .units import G, liquid_pressure_n_mm2

# Table 10b: hydrostatic loading, ratio -> (beta, alpha) for cases A/B/C and D.
_RATIOS_10B = [0.5, 1 / 1.75, 1 / 1.5, 1 / 1.25, 1.0, 1.25, 1.5, 1.75, 2.0]
_BETA_ABC = [0.0115, 0.0145, 0.0187, 0.0245, 0.0334, 0.0393, 0.0462, 0.0481, 0.0500]
_ALPHA_ABC = [0.0009, 0.0015, 0.0024, 0.0041, 0.0069, 0.0094, 0.0120, 0.0131, 0.0142]
_BETA_D = [0.0348, 0.0339, 0.0324, 0.0298, 0.0264, 0.0355, 0.0429, 0.0486, 0.0529]
_ALPHA_D = [0.0553, 0.0495, 0.0422, 0.0329, 0.0222, 0.0329, 0.0422, 0.0495, 0.0553]

# Table 10a: uniform loading, case A (all edges type 1).
_RATIOS_10A = [1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0]
_BETA_10A_A = [0.051, 0.067, 0.075, 0.080, 0.083, 0.083, 0.083, 0.083, 0.083, 0.083]
_ALPHA_10A_A = [0.014, 0.020, 0.024, 0.026, 0.028, 0.0281, 0.0282, 0.0284, 0.0284, 0.0284]


def _interp(xs: list[float], ys: list[float], x: float) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for x1, x2, y1, y2 in zip(xs, xs[1:], ys, ys[1:]):
        if x1 <= x <= x2:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return ys[-1]


def _panel_checks(
    name: str,
    lam,
    pressure: float,
    short_side_mm: float,
    beta: float,
    alpha: float,
    moment_id: str,
    defl_id: str,
    clause: str,
) -> list:
    md = beta * pressure * short_side_mm**2  # Eq 85/86, N*mm/mm
    u_comp = lam.allowable_unit_load / lam.glass_mass_kg_m2 if lam.glass_mass_kg_m2 else 0.0
    tg_comp = lam.thickness_mm / lam.glass_mass_kg_m2 if lam.glass_mass_kg_m2 else 0.0
    m_required = math.sqrt(6.0 * md / (u_comp * tg_comp)) if u_comp * tg_comp > 0 else math.inf
    e_b = lam.directions["hoop"]["flexural_modulus_n_mm2"]
    t_min = (alpha * pressure * short_side_mm**4 / (1.5 * e_b)) ** 0.25  # Eq 90
    return [
        check(
            moment_id,
            f"Required reinforcement for {name} bending",
            clause,
            lam.glass_mass_kg_m2,
            m_required,
            "kg/m2",
            section=name,
            details=f"M_D = {md:.1f} N*mm/mm, p = {pressure:.4f} N/mm²",
            equation="MD = β · p · b² ; mreq = √(6·MD/(ucomp·tg,comp)) ≤ msupplied",
        ),
        check(
            defl_id,
            f"Deflection-limited minimum {name} thickness",
            "10.9.5.4 / Eq 90",
            lam.thickness_mm,
            t_min,
            "mm",
            section=name,
            equation="tmin = (α · p · b⁴ / (1,5 · Eb))^0,25 ≤ t",
        ),
    ]


def design_rectangular(spec: TankSpec) -> DesignOutput:
    assumptions = [
        "Rectangular tank with flat supported bottom and stiffened walls, "
        "designed per 10.10.1 and 10.9.5.",
        "Wall panels use the Table 10b coefficients for edge case A (all "
        "edges built in); a flat top cover uses Table 10a case A.",
        "Stiffening ribs (10.10.2) are not designed automatically in this version.",
    ]
    factors = compute_design_factors(spec)
    assumptions.extend(factors.notes)

    L = spec.diameter_mm  # tank length
    Wd = spec.width_mm  # tank width
    H = spec.shell_height_mm  # tank height
    rho = spec.liquid_density_kg_m3
    resins = {r.name: r for r in spec.resins}
    used_resins = spec.used_resins()
    resin_cap = min(
        {r.kind: _resin_design_cap(r.kind, assumptions) for r in used_resins}.values()
    )
    liner_cap = _liner_design_cap(spec.thermoplastic_liner)

    floor_area_mm2 = L * Wd
    desired = spec.desired_capacity_l
    if desired is None:
        fill = H
    else:
        fill = min(desired * 1e6 / floor_area_mm2, H)
    capacity_l = floor_area_mm2 * fill / 1e6
    p_base = spec.design_pressure_mpa + liquid_pressure_n_mm2(rho, fill)

    side_layers = spec.section_layers("shell")
    side_lam = build_laminate(
        "Side walls", side_layers, resins, factors.k_tension, resin_cap, liner_cap
    )
    short_side = min(L, H)
    ratio = max(L, H) / short_side if short_side else 1.0
    beta_wall = _interp(_RATIOS_10B, _BETA_ABC, ratio)
    alpha_wall = _interp(_RATIOS_10B, _ALPHA_ABC, ratio)

    wall_checks = _panel_checks(
        "Side walls",
        side_lam,
        p_base,
        short_side,
        beta_wall,
        alpha_wall,
        "RECT-WALL-MOMENT",
        "RECT-WALL-DEFL",
        "10.10 / 10.9.5.2 / Eq 86, 89, 90",
    )
    wall_checks.extend(
        [
            check("RECT-WALL-TMIN", "Minimum side wall thickness", "8.5",
                  side_lam.thickness_mm, standards.MIN_LAMINATE_THICKNESS_MM, "mm",
                  section="Side walls", equation="t ≥ 3 mm"),
            _symmetry_check("Side walls", side_layers),
            _sequence_check("Side walls", side_layers),
        ]
    )

    bottom_layers = spec.section_layers("bottom")
    bottom_lam = build_laminate(
        "Bottom", bottom_layers, resins, factors.k_tension, resin_cap, liner_cap
    )
    bottom_checks = [
        check("RECT-BOTTOM-TMIN", "Minimum bottom laminate thickness", "8.5",
              bottom_lam.thickness_mm, standards.MIN_LAMINATE_THICKNESS_MM, "mm",
              section="Bottom", equation="t ≥ 3 mm"),
        _symmetry_check("Bottom", bottom_layers),
        _sequence_check("Bottom", bottom_layers),
    ]

    sections = [
        SectionResult(
            name="Side walls",
            kind="shell",
            area_m2=2.0 * (L + Wd) * H / 1e6,
            laminate=side_lam,
            applied_unit_load=p_base,
            checks=wall_checks,
            volume_l=2.0 * (L + Wd) * H * side_lam.thickness_mm / 1e6,
            capacity_volume_l=capacity_l,
            max_capacity_volume_l=floor_area_mm2 * H / 1e6,
            holds_liquid=True,
            parameters={
                "shape": "flat panels (rectangular)",
                "length_mm": L,
                "width_mm": Wd,
                "height_mm": H,
                "fill_height_mm": fill,
            },
        ),
        SectionResult(
            name="Bottom",
            kind="bottom",
            area_m2=floor_area_mm2 / 1e6,
            laminate=bottom_lam,
            applied_unit_load=p_base,
            checks=bottom_checks,
            volume_l=floor_area_mm2 * bottom_lam.thickness_mm / 1e6,
            parameters={"shape": "flat plate (fully supported)", "length_mm": L, "width_mm": Wd},
        ),
    ]
    all_checks = wall_checks + bottom_checks

    if spec.top_type == "flat_cover":
        top_layers = spec.section_layers("top")
        top_lam = build_laminate(
            "Top cover", top_layers, resins, factors.k_tension, resin_cap, liner_cap
        )
        p_top = max(
            spec.design_pressure_mpa,
            spec.vacuum_pressure_mpa
            + spec.snow_load_kn_m2 * 0.001
            + (1.5 * 0.001 if spec.top_walkable else 0.0),
        )
        top_short = min(L, Wd)
        top_ratio = max(L, Wd) / top_short if top_short else 1.0
        beta_top = _interp(_RATIOS_10A, _BETA_10A_A, top_ratio)
        alpha_top = _interp(_RATIOS_10A, _ALPHA_10A_A, top_ratio)
        top_checks = _panel_checks(
            "Top cover",
            top_lam,
            p_top,
            top_short,
            beta_top,
            alpha_top,
            "RECT-TOP-MOMENT",
            "RECT-TOP-DEFL",
            "10.9.5.2 / Eq 85, 89, 90",
        )
        top_checks.extend(
            [
                check("RECT-TOP-TMIN", "Minimum top cover thickness", "8.5",
                      top_lam.thickness_mm, standards.MIN_LAMINATE_THICKNESS_MM, "mm",
                      section="Top cover", equation="t ≥ 3 mm"),
                _symmetry_check("Top cover", top_layers),
                _sequence_check("Top cover", top_layers),
            ]
        )
        sections.append(
            SectionResult(
                name="Top cover",
                kind="top",
                area_m2=floor_area_mm2 / 1e6,
                laminate=top_lam,
                applied_unit_load=p_top,
                checks=top_checks,
                volume_l=floor_area_mm2 * top_lam.thickness_mm / 1e6,
                parameters={"shape": "flat panel (rectangular)", "length_mm": L, "width_mm": Wd},
            )
        )
        all_checks.extend(top_checks)

    desired_capacity_l = spec.desired_capacity_l or 0.0
    all_checks.append(
        check("GLOBAL-CAPACITY", "Tank liquid capacity is at least the desired capacity",
              "Design requirement / geometry", capacity_l, desired_capacity_l, "L",
              section="Global", details=f"fill height {fill:.0f} mm, capacity {capacity_l:.0f} L",
              equation="Vactual = Σ capacity volumes ≥ Vdesired")
    )
    all_checks.append(
        check("GLOBAL-HDT", "Resin HDT vs design temperature", "7.2",
              factors.hdt_actual_c, factors.hdt_required_c, "C", section="Global",
              equation="HDT ≥ TS + 20 °C (TS ≤ 60 °C) ; HDT ≥ TS + 40 °C (TS > 60 °C)")
    )

    populate_section_masses(sections)
    weight = weight_summary(sections, rho * capacity_l / 1000.0, G)

    design = {
        "geometry": {
            "tank_type": "rectangular",
            "diameter_mm": L,
            "shell_height_mm": H,
            "length_mm": L,
            "width_mm": Wd,
            "height_mm": H,
            "fill_height_mm": fill,
            "liquid_level_mm": fill,
            "desired_capacity_l": spec.desired_capacity_l,
        },
        "pressures_n_mm2": {
            "hydrostatic": liquid_pressure_n_mm2(rho, fill),
            "internal_design": p_base,
            "external": spec.vacuum_pressure_mpa,
        },
        "loads": {
            "q_hoop_n_mm": p_base * min(L, H) / 2.0,
            "qx_pressure_n_mm": p_base * H / 2.0,
            "qx_from_moment_n_mm": 0.0,
            "qx_weight_n_mm": 0.0,
        },
        "capacity": {"total_l": capacity_l, "total_m3": capacity_l / 1000.0},
        "weight": weight,
        "factors": factors.to_dict(),
        "check_summary": {
            "total": len(all_checks),
            "passed": sum(1 for c in all_checks if c.passed),
        },
    }
    return DesignOutput(
        factors=factors,
        sections=sections,
        checks=all_checks,
        design=design,
        assumptions=assumptions,
    )
