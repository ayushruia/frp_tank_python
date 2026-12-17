"""Design analysis for vertical cylindrical GRP tanks with flat bottom.

Implements the relevant calculation clauses of EN 13121-3:2008+A1:2010
for this configuration:

* 10.2  cylinders under pressure (Eq 11-14)
* 10.3  shell buckling (Eq 18, 21/22, 23)
* 10.6.1 flat supported bottoms and knuckle (Eq 43-52)
* 10.9.6 circular flat covers/panels (Eq 92, 96, 97)
* 8.2   allowable design strains and 8.2.5 test strain

Each check carries the clause/equation reference, the required value,
the calculated value and a margin so that the report is traceable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import standards
from .design_factors import DesignFactors, compute_design_factors
from .checks import check
from .laminate import build_laminate
from .models import (
    CheckResult,
    LaminateResult,
    SectionResult,
    TankSpec,
)
from .ring import TrapezoidSection
from .units import G, bar_to_n_mm2, liquid_pressure_n_mm2


@dataclass
class DesignOutput:
    factors: DesignFactors
    sections: list[SectionResult]
    checks: list[CheckResult]
    design: dict[str, object]
    assumptions: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------


def _symmetry_check(section: str, layers: list[Layer]) -> CheckResult:
    """Check that the stack is symmetrical about the mid-plane (8.4, 8.5).

    Layers are expanded by count and compared with their mirror image.
    """
    expanded: list[tuple] = []
    for layer in layers:
        for _ in range(layer.count):
            expanded.append(
                (
                    layer.reinforcement,
                    round(layer.mass_kg_m2, 6),
                    round(layer.glass_content_pct, 3),
                    layer.orientation,
                    round(layer.winding_angle_deg, 3),
                    round(layer.warp_fraction, 4),
                )
            )
    pairs = len(expanded) // 2
    mismatches = sum(
        1 for a, b in zip(expanded, reversed(expanded)) if a != b
    ) // 2
    return check(
        f"SYM-{section.upper().replace(' ', '-')}",
        "Laminate symmetry about the mid-plane",
        "8.4, 8.5",
        actual=float(mismatches),
        required=0.0,
        unit="pairs",
        section=section,
        details=(
            ""
            if mismatches == 0
            else f"{mismatches} of {pairs} layer pair(s) differ about the mid-plane; "
            "an unsymmetrical laminate requires measured properties (Annex B.1)"
        ),
        greater_or_equal=False,
        equation="layer(i) = layer(n + 1 − i) for all i",
        advisory=True,
    )


def _sequence_check(section: str, layers: list[Layer]) -> CheckResult:
    """Lay-up rule: CSM binds dissimilar reinforcement types.

    Two non-CSM layers may only be adjacent when both are FW (continuous
    filament winding).  CSM layers may be stacked freely, and every FW
    stack still needs a CSM interface to any other reinforcement type.
    """
    expanded: list[str] = []
    for layer in layers:
        expanded.extend([layer.reinforcement] * layer.count)
    violations: list[str] = []
    for i, (a, b) in enumerate(zip(expanded, expanded[1:]), start=1):
        if a != "CSM" and b != "CSM" and not (a == "FW" and b == "FW"):
            violations.append(f"{a}/{b} at laminae {i}-{i + 1}")
    return check(
        f"SEQ-{section.upper().replace(' ', '-')}",
        "Lay-up sequence: CSM binding layer between dissimilar reinforcements",
        "7.3, 15.4 (lay-up practice)",
        actual=float(len(violations)),
        required=0.0,
        unit="violations",
        section=section,
        details="; ".join(violations[:3]) if violations else "",
        greater_or_equal=False,
        equation="non-CSM layers may be adjacent only when both are FW",
    )


def _resin_design_cap(kind: str, assumptions: list[str]) -> float:
    if kind in standards.RESIN_MAX_DESIGN_STRAIN_PCT:
        return standards.RESIN_MAX_DESIGN_STRAIN_PCT[kind]
    cap = standards.RESIN_MAX_DESIGN_STRAIN_FALLBACK_PCT.get(kind, 0.10)
    assumptions.append(
        f"Resin type '{kind}' is not explicitly covered by 8.2.4; the "
        f"conservative design strain limit {cap:g} % was applied."
    )
    return cap


def _resin_test_cap(kind: str, assumptions: list[str]) -> float:
    if kind in standards.RESIN_MAX_TEST_STRAIN_PCT:
        return standards.RESIN_MAX_TEST_STRAIN_PCT[kind]
    cap = standards.RESIN_MAX_TEST_STRAIN_FALLBACK_PCT.get(kind, 0.133)
    assumptions.append(
        f"Resin type '{kind}' is not explicitly covered by 8.2.5; the "
        f"conservative test strain limit {cap:g} % was applied."
    )
    return cap


def _liner_design_cap(liner: str | None) -> float | None:
    if liner and liner in standards.THERMOPLASTIC_LINER_MAX_DESIGN_STRAIN_PCT:
        return standards.THERMOPLASTIC_LINER_MAX_DESIGN_STRAIN_PCT[liner]
    return None


def _liner_test_cap(liner: str | None) -> float | None:
    if liner and liner in standards.THERMOPLASTIC_LINER_MAX_TEST_STRAIN_PCT:
        return standards.THERMOPLASTIC_LINER_MAX_TEST_STRAIN_PCT[liner]
    return None


def _area_cylinder(diameter_mm: float, height_mm: float) -> float:
    return math.pi * diameter_mm * height_mm / 1e6


def _area_disc(diameter_mm: float) -> float:
    return math.pi * diameter_mm**2 / 4.0 / 1e6


def _area_knuckle(diameter_mm: float, radius_mm: float) -> float:
    if radius_mm <= 0:
        return 0.0
    # Pappus: quarter-circle arc length (pi*r/2) swept at the mean radius.
    arc = math.pi * radius_mm / 2.0
    return 2.0 * math.pi * (diameter_mm / 2.0) * arc / 1e6


def _area_cone(diameter_mm: float, slope_deg: float) -> float:
    radius = diameter_mm / 2.0
    slant = radius / math.cos(math.radians(slope_deg))
    return math.pi * radius * slant / 1e6


def _mass_per_m2(lam: LaminateResult) -> float:
    return lam.glass_mass_kg_m2 + lam.resin_mass_kg_m2


# --------------------------------------------------------------------------
# Main design routine
# --------------------------------------------------------------------------


def design_tank(spec: TankSpec) -> DesignOutput:
    assumptions: list[str] = [
        "Vertical cylindrical tank with continuously supported flat bottom.",
        "Shell courses are represented by a single uniform shell laminate "
        "designed at the most severe (bottom) pressure.",
        "Contents are carried by the tank base and are therefore excluded "
        "from the shell axial compressive load; they are included in the "
        "bottom/knuckle pressure loading.",
        "Access, snow and wind loads are treated as short-term loads.",
        "The buckling factor F is taken as 2*A1*A2*A3*A4*sqrt(A5) per Eq 5.",
    ]
    factors = compute_design_factors(spec)
    assumptions.extend(factors.notes)

    resins = {r.name: r for r in spec.resins}
    used_resins = spec.used_resins()
    D = spec.diameter_mm
    H = spec.shell_height_mm
    r = spec.knuckle_radius_mm
    rho = spec.liquid_density_kg_m3
    h_liquid = spec.liquid_level
    ts = spec.design_temperature_c

    resin_cap = min(
        {r.kind: _resin_design_cap(r.kind, assumptions) for r in used_resins}.values()
    )
    liner_cap = _liner_design_cap(spec.thermoplastic_liner)

    # ---- pressures (9.4.2) ------------------------------------------------
    p_hydro = liquid_pressure_n_mm2(rho, h_liquid)
    p_int = bar_to_n_mm2(spec.design_pressure_bar) + p_hydro
    p_vac = bar_to_n_mm2(spec.vacuum_pressure_bar)
    p_wind = spec.wind_pressure_kn_m2 * 0.001 * (1.6 if spec.top_type == "open" else 0.6)
    p_ext = p_vac + p_wind
    if spec.wind_pressure_kn_m2 > 0:
        assumptions.append(
            "Wind external pressure uses 9.2.2: 0,6 x dynamic wind pressure "
            "for closed vessels, 1,6 x for open-top tanks."
        )
    if spec.test_pressure_bar is not None:
        p_test = bar_to_n_mm2(spec.test_pressure_bar) + p_hydro
    elif spec.design_pressure_bar > 0:
        p_test = 1.5 * bar_to_n_mm2(spec.design_pressure_bar) + p_hydro
        assumptions.append(
            "Test pressure not supplied: 1,5 x maximum allowable pressure plus "
            "hydrostatic head was used for the test strain check (8.2.5). "
            "Confirm against Annex C before testing."
        )
    else:
        p_test = p_hydro
        assumptions.append(
            "Open tank: the test condition is assumed to be water fill at the "
            "design liquid level for the test strain check (8.2.5)."
        )

    sections: list[SectionResult] = []
    checks: list[CheckResult] = []

    # =====================================================================
    # Shell courses (10.2 / 10.3)
    # =====================================================================
    if spec.shell_courses:
        courses = [
            (f"Shell course {i}", course.height_mm, course.layers)
            for i, course in enumerate(spec.shell_courses, start=1)
        ]
        assumptions.append(
            "The shell is divided into courses of different thickness; each "
            "course is checked at the pressure of its lower edge with its own "
            "laminate, and buckling uses the ring stiffener spacing over the "
            "full shell height."
        )
    else:
        courses = [("Shell", H, spec.section_layers("shell"))]

    ring_sections = [x for x in spec.extra_sections if x.kind == "stiffener_ring"]
    ring_count = sum(x.count for x in ring_sections)
    ls = H / (ring_count + 1) if ring_count else H

    course_lams = [
        build_laminate(name, layers, resins, factors.k_tension, resin_cap, liner_cap)
        for name, _, layers in courses
    ]
    w_laminate = sum(
        _mass_per_m2(lam) * _area_cylinder(D, height)
        for lam, (_, height, _) in zip(course_lams, courses)
    )
    w_shell = w_laminate * G  # N
    qx_w = w_shell / (math.pi * D)  # Eq 14
    wind_moment = p_wind * D * H * (H / 2.0)  # N*mm at the base
    qx_m_strength = 4.0 * (wind_moment / factors.a5_tension) / (math.pi * D**2)  # Eq 13
    qx_m_buckling = 4.0 * (wind_moment / math.sqrt(factors.a5_flexural)) / (
        math.pi * D**2
    )  # Eq 13, stability case

    test_cap = min(
        {r.kind: _resin_test_cap(r.kind, assumptions) for r in used_resins}.values()
    )
    liner_test_cap = _liner_test_cap(spec.thermoplastic_liner)
    if liner_test_cap is not None:
        test_cap = min(test_cap, liner_test_cap)
    p_test_base = max(p_test - p_hydro, 0.0)

    q_hoop = 0.0
    qx_p = 0.0
    qx_c = 0.0
    qx_strength_c = 0.0
    cumulative = 0.0
    for index, ((name, height, layers), shell_lam) in enumerate(
        zip(courses, course_lams), start=1
    ):
        z_bottom = cumulative
        z_top = z_bottom + height
        cumulative = z_top
        prefix = "SHELL" if len(courses) == 1 else f"CS{index}"

        p_course = bar_to_n_mm2(spec.design_pressure_bar) + liquid_pressure_n_mm2(
            rho, max(h_liquid - z_bottom, 0.0)
        )
        q_hoop_c = p_course * D / 2.0  # Eq 11
        qx_p_c = p_course * D / 4.0  # Eq 12
        qx_strength_t_c = qx_p_c + qx_m_strength
        qx_strength_c_c = qx_p_c + qx_m_strength + qx_w
        q_hoop = max(q_hoop, q_hoop_c)
        qx_p = max(qx_p, qx_p_c)
        qx_strength_c = max(qx_strength_c, qx_strength_c_c)

        t_shell = shell_lam.thickness_mm
        cap_hoop = shell_lam.directions["hoop"]["allowable_unit_load"]
        cap_axial = shell_lam.directions["axial"]["allowable_unit_load"]

        shell_checks = [
            check(
                f"{prefix}-HOOP",
                "Shell circumferential membrane strength",
                "10.2.1 / Eq 11",
                q_hoop_c,
                cap_hoop,
                "N/mm",
                section=name,
                details=f"q_phi = p_D * D / 2 with p_D = {p_course:.4f} N/mm^2",
                greater_or_equal=False,
                equation="qφ = pD · D / 2 ≤ all.Uφ",
            ),
            check(
                f"{prefix}-AXL",
                "Shell axial membrane strength (worst of tension/compression)",
                "10.2.2 / Eq 12-14, 17",
                max(qx_strength_t_c, qx_strength_c_c),
                cap_axial,
                "N/mm",
                section=name,
                details=(
                    f"q_x,p={qx_p_c:.3f}; q_x,M={qx_m_strength:.3f}; "
                    f"q_x,w={qx_w:.3f} N/mm"
                ),
                greater_or_equal=False,
                equation="qx = qx,p + qx,M + qx,w ≤ all.Ux",
            ),
        ]

        e_hoop_b = shell_lam.directions["hoop"]["flexural_modulus_n_mm2"]
        e_ax = shell_lam.directions["axial"]["flexural_modulus_n_mm2"]
        qx_c_c = qx_m_buckling + qx_w + (p_ext * D / 4.0 if p_ext > 0 else 0.0)
        qx_c = max(qx_c, qx_c_c)
        k_buckle = 0.84 / (1.0 + D / (200.0 * t_shell))
        uc = k_buckle * math.sqrt(e_hoop_b * e_ax) * t_shell**2 / D  # Eq 18
        if qx_c_c > 0:
            shell_checks.append(
                check(
                    f"{prefix}-BUCK-AX",
                    "Shell axial (compressive) buckling",
                    "10.3.2 / Eq 18",
                    uc / qx_c_c,
                    factors.f_buckling,
                    "-",
                    section=name,
                    details=f"u_c={uc:.3f} N/mm, q_x,c={qx_c_c:.3f} N/mm",
                    equation="uc = k · √(Eφb · Ex) · t² / D ; k = 0,84 / (1 + D/(200·t)) ; uc / qx,c ≥ F",
                )
            )

        if ls <= 6.0 * D:
            pc = (
                2.40
                * (e_hoop_b**3 * e_ax) ** 0.25
                * (D / ls)
                * (t_shell / D) ** 2.5
            )  # Eq 21
            buck_case = "short cylinder (L_S <= 6D), Eq 21"
        else:
            pc = 2.1 * e_hoop_b * (t_shell / D) ** 3  # Eq 22
            buck_case = "long cylinder (L_S > 6D), Eq 22"

        if p_ext > 0:
            shell_checks.append(
                check(
                    f"{prefix}-BUCK-RAD",
                    "Shell circumferential buckling under external pressure",
                    "10.3.3 / Eq 21-22",
                    pc / p_ext,
                    factors.f_buckling,
                    "-",
                    section=name,
                    details=f"p_c={pc:.4f} N/mm^2, p_ext={p_ext:.4f} N/mm^2; {buck_case}",
                    equation="pc = 2,40 · ⁴√(Eφb³ · Ex) · (D/LS) · (t/D)^2,5 ; pc / pD ≥ F",
                )
            )
            lhs = (qx_c_c * factors.f_buckling / uc) ** 1.25 if uc else 0.0
            lhs += (p_ext * factors.f_buckling / pc) ** 1.25 if pc else 0.0
            shell_checks.append(
                check(
                    f"{prefix}-BUCK-COMB",
                    "Combined axial and radial buckling interaction",
                    "10.3.4 / Eq 23",
                    lhs,
                    1.0,
                    "-",
                    section=name,
                    details="(q_xc*F/u_c)^1,25 + (p_D*F/p_c)^1,25 <= 1",
                    greater_or_equal=False,
                    equation="(qx,c · F / uc)^1,25 + (pD · F / pc)^1,25 ≤ 1",
                )
            )

        shell_checks.append(
            check(
                f"{prefix}-TMIN",
                "Minimum laminate thickness",
                "8.5",
                t_shell,
                standards.MIN_LAMINATE_THICKNESS_MM,
                "mm",
                section=name,
                equation="t ≥ 3 mm",
            )
        )
        shell_checks.append(_symmetry_check(name, layers))
        shell_checks.append(_sequence_check(name, layers))

        # Test strain (8.2.5), at the pressure of this course's lower edge.
        xlam_hoop = shell_lam.directions["hoop"]["unit_modulus"]
        xlam_axial = shell_lam.directions["axial"]["unit_modulus"]
        p_test_course = p_test_base + liquid_pressure_n_mm2(
            rho, max(h_liquid - z_bottom, 0.0)
        )
        eps_test_hoop = (
            100.0 * (p_test_course * D / 2.0) / xlam_hoop if xlam_hoop else math.inf
        )
        eps_test_axial = (
            100.0 * (p_test_course * D / 4.0) / xlam_axial if xlam_axial else math.inf
        )
        shell_checks.append(
            check(
                f"{prefix}-TEST",
                "Strain during pressure test",
                "8.2.5",
                max(eps_test_hoop, eps_test_axial),
                test_cap,
                "%",
                section=name,
                details=f"test pressure {p_test_course:.4f} N/mm^2 (gauge + head)",
                greater_or_equal=False,
                equation="εtest = 100 · qtest / Xlam ≤ εallow",
            )
        )

        liquid_in_course = max(0.0, min(z_top, h_liquid) - z_bottom)
        sections.append(
            SectionResult(
                name=name,
                kind="shell",
                area_m2=_area_cylinder(D, height),
                laminate=shell_lam,
                applied_unit_load=max(q_hoop_c, qx_strength_c_c),
                checks=shell_checks,
                volume_l=math.pi * (D / 2.0) ** 2 * height / 1e6,
                capacity_volume_l=math.pi * (D / 2.0) ** 2 * liquid_in_course / 1e6,
                holds_liquid=True,
                parameters={
                    "diameter_mm": D,
                    "height_mm": height,
                    "z_bottom_mm": z_bottom,
                    "liquid_level_mm": h_liquid,
                },
            )
        )
        checks.extend(shell_checks)

    # =====================================================================
    # Bottom (fully supported) and knuckle, 10.6.1
    # =====================================================================
    bottom_layers = spec.section_layers("bottom")
    bottom_lam = build_laminate(
        "Bottom", bottom_layers, resins, factors.k_tension, resin_cap, liner_cap
    )
    knuckle_layers = spec.section_layers("knuckle") or bottom_layers
    knuckle_lam = build_laminate(
        "Knuckle", knuckle_layers, resins, factors.k_tension, resin_cap, liner_cap
    )
    tk = knuckle_lam.thickness_mm
    p_bottom = p_int  # hydrostatic + overpressure at the base

    bottom_checks = [
        check(
            "BOTTOM-TMIN",
            "Minimum bottom laminate thickness",
            "8.5",
            bottom_lam.thickness_mm,
            standards.MIN_LAMINATE_THICKNESS_MM,
            "mm",
            section="Bottom",
        equation="t ≥ 3 mm",
        ),
        _symmetry_check("Bottom", bottom_layers),
        _sequence_check("Bottom", bottom_layers),
    ]
    knuckle_checks = [
        check(
            "KNUCKLE-TMIN",
            "Minimum knuckle laminate thickness",
            "8.5",
            tk,
            standards.MIN_LAMINATE_THICKNESS_MM,
            "mm",
            section="Knuckle",
        equation="t ≥ 3 mm",
        ),
        _symmetry_check("Knuckle", knuckle_layers),
        _sequence_check("Knuckle", knuckle_layers),
    ]

    if r > 30.0 or r / D > 0.05:
        kp = (
            0.22
            + (0.6 + 0.0566 * D / tk) * ((2.0 * r) / D) ** 1.15
            - 4.44 * (tk / D)
            - 0.04
        )
        kp = max(kp, 0.22)  # Eq 44
        qxk1 = 3.0 * kp * p_bottom * D  # Eq 43
        kn = 1.38 + 0.41 * (r / tk) ** 1.15  # Eq 46 (conservative first term)
        qxk2 = 6.0 * kn * (qx_w + qx_m_strength)  # Eq 45
        assumptions.append(
            "Knuckle Eq 46 uses k_n = 1,38 + 0,41*(r/t_k)^1,15; the second "
            "(subtracted) term of the equation could not be reliably "
            "reconstructed from the source document, so it was omitted, "
            "which raises k_n and is therefore conservative."
        )
        qxk = max(qxk1 + 0.3 * qxk2, qxk2 + 0.3 * qxk1)  # Eq 47/48
    else:
        if bottom_lam.thickness_mm <= tk:
            qxk1 = 0.72 * p_bottom * D  # Eq 50
        else:
            qxk1 = 0.90 * p_bottom * D  # Eq 51
        qxk = qxk1

    m_d = wind_moment / factors.a5_tension
    qxk_max = (
        w_shell / (math.pi * D) + 4.0 * m_d / (math.pi * D**2) + qxk  # Eq 49 / 52
    )
    knuckle_capacity = knuckle_lam.directions["axial"]["allowable_unit_load"]
    knuckle_checks.append(
        check(
            "KNUCKLE-AXL",
            "Axial unit load at shell/bottom knuckle",
            "10.6.1.2-10.6.1.3 / Eq 43-52",
            qxk_max,
            knuckle_capacity,
            "N/mm",
            section="Knuckle",
            details=f"q_xk={qxk:.3f} N/mm plus global axial loads",
            greater_or_equal=False,
        equation="qxk,max = WD/(π·D) ± 4·MD/(π·D²) ± qxk ≤ all.Ux,knuckle",
        )
    )
    bottom_checks.append(
        check(
            "BOTTOM-HOOP",
            "Circumferential unit load at bottom",
            "10.6.1.2 / Eq 11",
            q_hoop,
            bottom_lam.directions["hoop"]["allowable_unit_load"],
            "N/mm",
            section="Bottom",
            greater_or_equal=False,
        equation="qφ = pD · D / 2 ≤ all.Uφ",
        )
    )

    sections.append(
        SectionResult(
            name="Bottom",
            kind="bottom",
            area_m2=_area_disc(D),
            laminate=bottom_lam,
            applied_unit_load=q_hoop,
            checks=bottom_checks,
            volume_l=_area_disc(D) * bottom_lam.thickness_mm,
            parameters={"diameter_mm": D},
        )
    )
    checks.extend(bottom_checks)

    knuckle_area = _area_knuckle(D, r)
    if knuckle_area > 0:
        sections.append(
            SectionResult(
                name="Knuckle",
                kind="knuckle",
                area_m2=knuckle_area,
                laminate=knuckle_lam,
                applied_unit_load=qxk_max,
                checks=knuckle_checks,
                volume_l=knuckle_area * knuckle_lam.thickness_mm,
                parameters={
                    "diameter_mm": D,
                    "knuckle_radius_mm": r,
                },
            )
        )
    else:
        bottom_checks.extend(knuckle_checks)
    checks.extend(knuckle_checks)

    # =====================================================================
    # Top: conical cover (10.4.5) or flat cover (10.9.6)
    # =====================================================================
    phi_deg = 90.0 - spec.cone_slope_deg
    phi = math.radians(phi_deg)
    cone_in_range = (
        spec.top_type == "cone"
        and 60.0 <= phi_deg <= 75.0
        and 0.0 <= r / D <= 0.1
    )
    if spec.top_type == "cone" and not cone_in_range:
        assumptions.append(
            f"Cone slope {spec.cone_slope_deg:g}° gives a half apex angle of {phi_deg:g}°, "
            "outside the 60–75° range of 10.4.5.1; the cover is designed as a flat "
            "plate as permitted there."
        )
    if cone_in_range:
        top_layers = spec.section_layers("top")
        top_lam = build_laminate(
            "Cone top", top_layers, resins, factors.k_tension, resin_cap, liner_cap
        )
        p_top = bar_to_n_mm2(spec.design_pressure_bar)
        p_snow = spec.snow_load_kn_m2 * 0.001
        p_access = 1.5 * 0.001 if spec.top_walkable else 0.0
        p_top_design = max(p_top, p_vac + p_snow + p_access)
        tk_top = top_lam.thickness_mm
        rd = r / D
        alpha_b = 51.6 * rd**2 + 7.6 * rd + 0.13  # Eq 36a
        beta_b = 51.6 * rd**1.6 - 8.18 * rd + 0.52  # Eq 36b
        qx_cone = (
            alpha_b
            * p_top_design
            * (1.0 / (math.sin(phi) * math.cos(phi)))
            * (D / tk_top) ** (1.0 + beta_b)
            * tk_top
        )  # Eq 35
        cone_capacity = top_lam.directions["axial"]["allowable_unit_load"]
        e_b_top = top_lam.directions["hoop"]["flexural_modulus_n_mm2"]
        pc_cone = (
            13.58
            * e_b_top
            * math.sin(phi)
            * math.cos(phi) ** 1.5
            * (tk_top / D) ** 2.5
        )  # Eq 37
        top_checks = [
            check(
                "CONE-AXL",
                "Axial unit load in the conical cover",
                "10.4.5.1 / Eq 35, 36",
                qx_cone,
                cone_capacity,
                "N/mm",
                section="Cone top",
                details=f"Φ = {phi_deg:g}° (slope {spec.cone_slope_deg:g}°), "
                f"αb = {alpha_b:.3f}, βb = {beta_b:.3f}",
                greater_or_equal=False,
                equation="qx = αb · pD · 1/(sinΦ·cosΦ) · (D/tk)^(1+βb) · tk ≤ all.Ux",
            ),
        ]
        if p_ext > 0:
            top_checks.append(
                check(
                    "CONE-BUCK",
                    "Buckling of the conical cover under external pressure",
                    "10.4.5.2 / Eq 37",
                    pc_cone / p_ext,
                    factors.f_buckling,
                    "-",
                    section="Cone top",
                    details=f"pc = {pc_cone:.4f} N/mm², p_ext = {p_ext:.4f} N/mm²",
                    equation="pc = 13,58 · Eb · sinΦ · cos^1,5Φ · (t/D)^2,5 ; pc / pD ≥ F",
                )
            )
        top_checks.extend(
            [
                check(
                    "CONE-TMIN",
                    "Minimum cone top laminate thickness",
                    "8.5",
                    tk_top,
                    standards.MIN_LAMINATE_THICKNESS_MM,
                    "mm",
                    section="Cone top",
                    equation="t ≥ 3 mm",
                ),
                _symmetry_check("Cone top", top_layers),
                _sequence_check("Cone top", top_layers),
            ]
        )
        sections.append(
            SectionResult(
                name="Cone top",
                kind="top",
                area_m2=_area_cone(D, spec.cone_slope_deg),
                laminate=top_lam,
                applied_unit_load=max(qx_cone, pc_cone),
                checks=top_checks,
                volume_l=(
                    math.pi
                    * (D / 2.0) ** 2
                    * ((D / 2.0) * math.tan(math.radians(spec.cone_slope_deg)))
                    / 3.0
                    / 1e6
                ),
                parameters={
                    "diameter_mm": D,
                    "slope_deg": spec.cone_slope_deg,
                    "half_apex_deg": phi_deg,
                },
            )
        )
        checks.extend(top_checks)

    if spec.top_type in {"flat_cover", "cone"} and not cone_in_range:
        top_layers = spec.section_layers("top")
        top_lam = build_laminate(
            "Top cover", top_layers, resins, factors.k_tension, resin_cap, liner_cap
        )
        p_top = bar_to_n_mm2(spec.design_pressure_bar)
        p_snow = spec.snow_load_kn_m2 * 0.001
        p_access = 0.0
        local_access_load = 0.0
        if spec.top_walkable:
            p_access = 1.5 * 0.001  # 1,5 kN/m^2
            local_access_load = 1500.0  # 1,5 kN over 300 mm diameter
        p_top_ext = p_vac + p_snow + p_access
        p_top_design = max(p_top, p_top_ext)
        dp = D
        beta1 = 0.03125 if spec.top_edge_type == "type1" else 0.0516
        mp = beta1 * p_top_design * dp**2  # Eq 92, N*mm/mm
        md = mp
        u_comp = (
            top_lam.allowable_unit_load / top_lam.glass_mass_kg_m2
            if top_lam.glass_mass_kg_m2
            else 0.0
        )
        tg_comp = (
            top_lam.thickness_mm / top_lam.glass_mass_kg_m2
            if top_lam.glass_mass_kg_m2
            else 0.0
        )
        m_required = (
            math.sqrt(6.0 * md / (u_comp * tg_comp)) if u_comp * tg_comp > 0 else math.inf
        )
        alpha1 = 0.01066 if spec.top_edge_type == "type1" else 0.04347
        alpha2 = 0.05431 if spec.top_edge_type == "type1" else 0.013787
        e_b = top_lam.directions["hoop"]["flexural_modulus_n_mm2"]
        t_min = (
            alpha1 * p_top_design * dp**4 / (1.5 * e_b)
            + alpha2 * local_access_load * dp**2 / (1.5 * e_b)
        ) ** 0.25  # Eq 97

        top_checks = [
            check(
                "TOP-MOMENT",
                "Required reinforcement for flat cover bending",
                "10.9.6.1 / Eq 92, 96",
                top_lam.glass_mass_kg_m2,
                m_required,
                "kg/m2",
                section="Top cover",
                details=f"M_D={md:.1f} N*mm/mm, p_D={p_top_design:.4f} N/mm^2",
            equation="MD = β1 · pD · dp² ; mreq = √(6 · MD / (ucomp · tg,comp)) ≤ msupplied",
            ),
            check(
                "TOP-DEFL",
                "Deflection-limited minimum cover thickness",
                "10.9.6.3 / Eq 97",
                top_lam.thickness_mm,
                t_min,
                "mm",
                section="Top cover",
            equation="tmin = (α1 · pD · dp⁴ / (1,5 · Eb) + α2 · W · dp² / (1,5 · Eb))^0,25 ≤ t",
            ),
            check(
                "TOP-TMIN",
                "Minimum top cover laminate thickness",
                "8.5",
                top_lam.thickness_mm,
                standards.MIN_LAMINATE_THICKNESS_MM,
                "mm",
                section="Top cover",
            equation="t ≥ 3 mm",
            ),
            _symmetry_check("Top cover", top_layers),
            _sequence_check("Top cover", top_layers),
        ]
        sections.append(
            SectionResult(
                name="Top cover",
                kind="top",
                area_m2=_area_disc(D),
                laminate=top_lam,
                applied_unit_load=md,
                checks=top_checks,
                volume_l=_area_disc(D) * top_lam.thickness_mm,
                parameters={
                    "diameter_mm": D,
                    "edge_type": spec.top_edge_type,
                },
            )
        )
        checks.extend(top_checks)

    # =====================================================================
    # Additional / optional sections (stiffener rings, custom sections)
    # =====================================================================
    for index, extra in enumerate(spec.extra_sections, start=1):
        extra_lam = build_laminate(
            extra.name, extra.layers, resins, factors.k_tension, resin_cap, liner_cap
        )
        extra_checks = [
            check(
                f"EXTRA{index}-TMIN",
                "Minimum laminate thickness",
                "8.5",
                extra_lam.thickness_mm,
                standards.MIN_LAMINATE_THICKNESS_MM,
                "mm",
                section=extra.name,
                equation="t ≥ 3 mm",
            ),
            _symmetry_check(extra.name, extra.layers),
            _sequence_check(extra.name, extra.layers),
        ]
        if extra.kind == "stiffener_ring":
            ring_section = TrapezoidSection(
                base_width_mm=extra.ring_width_mm,
                tip_width_mm=extra.ring_tip_width_mm,
                depth_mm=extra.ring_depth_mm,
            )
            area = math.pi * D * extra.ring_width_mm * extra.count / 1e6
            volume_l = ring_section.area_mm2 * math.pi * D * extra.count / 1e6
            second_moment = ring_section.second_moment_mm4
            e_ring = extra_lam.directions["hoop"]["flexural_modulus_n_mm2"]
            p_ring = p_ext  # ring stiffness is a buckling check for external pressure
            stiffness_required = p_ring * ls * D**3 * factors.f_buckling / 24.0
            extra_checks.append(
                check(
                    f"EXTRA{index}-RING",
                    "Ring stiffener stiffness",
                    "10.3.5 / Eq 24a",
                    e_ring * second_moment,
                    stiffness_required,
                    "N·mm²",
                    section=extra.name,
                    details=(
                        f"L_S = {ls:.0f} mm, {ring_count} ring(s), "
                        f"p_D = {p_ring:.5f} N/mm², F = {factors.f_buckling:.3f}, "
                        f"trapezoid I = {second_moment:,.0f} mm⁴, D_s ≈ D"
                    ),
                    equation="Es · Is ≥ pD · Ls · Ds³ · F / 24",
                )
            )
            applied = stiffness_required
            parameters = {
                "diameter_mm": D,
                "count": extra.count,
                "base_width_mm": extra.ring_width_mm,
                "tip_width_mm": extra.ring_tip_width_mm,
                "depth_mm": extra.ring_depth_mm,
                "area_mm2": round(ring_section.area_mm2, 1),
                "second_moment_mm4": round(ring_section.second_moment_mm4, 1),
            }
        else:
            area = extra.area_m2 or 0.0
            volume_l = extra.volume_l or 0.0
            applied = 0.0
            parameters = {
                "area_m2": area,
                "volume_l": volume_l,
                "holds_liquid": extra.holds_liquid,
            }
        sections.append(
            SectionResult(
                name=extra.name,
                kind=extra.kind,
                area_m2=area,
                laminate=extra_lam,
                applied_unit_load=applied,
                checks=extra_checks,
                volume_l=volume_l,
                capacity_volume_l=volume_l if extra.holds_liquid else 0.0,
                holds_liquid=extra.holds_liquid,
                parameters=parameters,
            )
        )
        checks.extend(extra_checks)

    # =====================================================================
    # Global checks
    # =====================================================================
    global_checks = [
        check(
            "GLOBAL-HDT",
            "Resin HDT vs design temperature",
            "7.2",
            factors.hdt_actual_c,
            factors.hdt_required_c,
            "C",
            section="Global",
        equation="HDT ≥ TS + 20 °C (TS ≤ 60 °C) ; HDT ≥ TS + 40 °C (TS > 60 °C)",
        ),
        check(
            "GLOBAL-K",
            "Overall design factor K not below Table 6 minimum",
            "7.8.4.2 / Table 6",
            factors.k_tension,
            factors.k_minimum,
            "-",
            section="Global",
            details=f"A1={factors.a1}, A2={factors.a2}, A3={factors.a3:.3f}, "
            f"A5(tension)={factors.a5_tension:g}",
        equation="K = 2 · A1 · A2 · A3 · A4 · A5 ≥ Kmin (Table 6)",
        ),
        check(
            "GLOBAL-F",
            "Buckling design factor F not below Table 6 minimum",
            "7.8.4.2 / Table 6",
            factors.f_buckling,
            factors.f_minimum,
            "-",
            section="Global",
        equation="F = 2 · A1 · A2 · A3 · A4 · √A5 ≥ Fmin (Table 6)",
        ),
    ]
    checks.extend(global_checks)

    capacity_l = sum(s.capacity_volume_l for s in sections)
    design = {
        "geometry": {
            "diameter_mm": D,
            "shell_height_mm": H,
            "knuckle_radius_mm": r,
            "liquid_level_mm": h_liquid,
        },
        "capacity": {
            "total_l": capacity_l,
            "total_m3": capacity_l / 1000.0,
        },
        "pressures_n_mm2": {
            "hydrostatic": p_hydro,
            "internal_design": p_int,
            "external": p_ext,
            "wind": p_wind,
            "test": p_test,
        },
        "loads": {
            "q_hoop_n_mm": q_hoop,
            "qx_pressure_n_mm": qx_p,
            "qx_wind_moment_n_mm": wind_moment,
            "qx_from_moment_n_mm": qx_m_strength,
            "qx_weight_n_mm": qx_w,
            "qx_compression_n_mm": qx_c,
            "shell_mass_kg": w_laminate,
        },
        "factors": factors.to_dict(),
        "check_summary": {
            "total": len(checks),
            "passed": sum(1 for c in checks if c.passed),
        },
    }
    return DesignOutput(
        factors=factors,
        sections=sections,
        checks=checks,
        design=design,
        assumptions=assumptions,
    )
