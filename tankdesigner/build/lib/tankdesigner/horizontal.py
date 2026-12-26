"""Horizontal cylindrical tank design, EN 13121-3 clause 10.11.2.

Two rigid saddles, flat ends (h = 0 in the standard's equations), internal
pressure and/or vacuum.  The vessel is treated as a beam on two supports
(Eq 107-109) and the saddle region is checked with the K factors of
Tables 13-16 (Eq 110-127).  Ring-stiffened saddle details of 10.11.3 are
not included.
"""

from __future__ import annotations

import math

from . import standards
from .checks import check
from .design import (
    DesignOutput,
    _area_disc,
    _area_torispherical,
    _kd_torispherical,
    _liner_design_cap,
    _liner_test_cap,
    _mass_per_m2,
    _resin_design_cap,
    _resin_test_cap,
    _sequence_check,
    _symmetry_check,
)
from .design_factors import compute_design_factors
from .laminate import build_laminate
from .models import (
    CheckResult,
    SectionResult,
    TankSpec,
    populate_section_masses,
    weight_summary,
)
from .units import G, liquid_pressure_n_mm2

# Table 13: saddle angle -> (K1, K2), unstiffened shell with A > D/4
_TABLE13 = {
    120.0: (0.107, 0.192),
    135.0: (0.132, 0.234),
    150.0: (0.161, 0.279),
    165.0: (0.193, 0.328),
    180.0: (0.229, 0.380),
}
# Table 15: saddle angle -> K5
_TABLE15 = {120.0: 0.76, 135.0: 0.711, 150.0: 0.673, 165.0: 0.645, 180.0: 0.624}
# Table 16: K6 for 2A/D < 0,5 and >= 1,0, per saddle angle
_TABLE16 = {
    "lt0.5": {120.0: 0.0132, 135.0: 0.0103, 150.0: 0.0079, 165.0: 0.0059, 180.0: 0.0041},
    "ge1.0": {120.0: 0.0528, 135.0: 0.0413, 150.0: 0.0316, 165.0: 0.0238, 180.0: 0.0165},
}
# Table 14: saddle angle -> K3 (A > D/4, A < D/4) for unstiffened shell or
# rings adjacent to the saddle.  Rings in the saddle plane use 0,319.
_TABLE14 = {
    120.0: (1.171, 0.880),
    135.0: (0.958, 0.654),
    150.0: (0.799, 0.485),
    165.0: (0.675, 0.357),
    180.0: (0.577, 0.260),
}


def _interp(table: dict[float, float], x: float) -> float:
    keys = sorted(table)
    x = min(max(x, keys[0]), keys[-1])
    for lo, hi in zip(keys, keys[1:]):
        if lo <= x <= hi:
            return table[lo] + (table[hi] - table[lo]) * (x - lo) / (hi - lo)
    return table[x]


def _segment_area(radius: float, height: float) -> float:
    """Area of the circular segment below ``height`` (mm²)."""
    height = min(max(height, 0.0), 2.0 * radius)
    return (
        radius**2 * math.acos((radius - height) / radius)
        - (radius - height) * math.sqrt(max(2.0 * radius * height - height**2, 0.0))
    )


def _fill_height(radius: float, length: float, capacity_l: float) -> float:
    target = capacity_l * 1e6
    lo, hi = 0.0, 2.0 * radius
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _segment_area(radius, mid) * length < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def design_horizontal(spec: TankSpec) -> DesignOutput:
    assumptions = [
        "Horizontal cylindrical tank on two rigid saddles, flat ends (h = 0), "
        "designed per 10.11.2 (rigid saddle support analysis).",
        "The saddle-to-tangent distance A defaults to L/4 when not supplied.",
        "Flexible saddle/sling supports (10.11.3) are not covered by this version.",
        "Extra sections (rings, custom) beyond the shell are not analysed for "
        "horizontal vessels.",
    ]
    factors = compute_design_factors(spec)
    assumptions.extend(factors.notes)

    D = spec.diameter_mm
    R = D / 2.0
    L = spec.shell_height_mm  # cylindrical length between tangent lines
    A = spec.saddle_distance_mm if spec.saddle_distance_mm is not None else L / 4.0
    theta = spec.saddle_angle_deg
    b1 = spec.saddle_width_mm
    rho = spec.liquid_density_kg_m3
    resins = {r.name: r for r in spec.resins}
    used_resins = spec.used_resins()
    resin_cap = min(
        {r.kind: _resin_design_cap(r.kind, assumptions) for r in used_resins}.values()
    )
    liner_cap = _liner_design_cap(spec.thermoplastic_liner)

    shell_layers = spec.section_layers("shell")
    shell_lam = build_laminate(
        "Shell", shell_layers, resins, factors.k_tension, resin_cap, liner_cap
    )
    t = shell_lam.thickness_mm
    cap_hoop = shell_lam.directions["hoop"]["allowable_unit_load"]
    cap_axial = shell_lam.directions["axial"]["allowable_unit_load"]

    capacity_max_l = math.pi * R**2 * L / 1e6
    desired = spec.desired_capacity_l
    if desired is None:
        fill = R
    else:
        fill = _fill_height(R, L, min(desired, capacity_max_l))
    capacity_l = _segment_area(R, fill) * L / 1e6

    p_bottom = spec.design_pressure_mpa + liquid_pressure_n_mm2(rho, fill)
    p_vac = spec.vacuum_pressure_mpa
    p_wind = spec.wind_pressure_kn_m2 * 0.001 * (1.6 if spec.top_type == "open" else 0.6)
    p_ext = p_vac + p_wind

    underground = spec.underground
    uplift_n = 0.0
    p_net_underground = 0.0
    p_net_ul = 0.0
    p_net_earth = 0.0
    if underground:
        # Scenario 1 - UL 1316 Section 18: burial depth at least 2,13 m,
        # pit flooded to grade, plus 17,9 kPa vacuum on an empty tank.
        cover = max(spec.burial_depth_mm, 2130.0)
        if spec.burial_depth_mm < 2130.0:
            assumptions.append(
                "UL 1316 requires a rated burial depth of at least 2,13 m; "
                "2,13 m was used for the buried load case."
            )
        groundwater_depth = (
            spec.groundwater_depth_mm if spec.groundwater_depth_mm is not None else 0.0
        )
        water_height = max(cover + D - groundwater_depth, 0.0)
        p_flood = 9.81e-6 * water_height
        p_vacuum_ul = 0.0179  # 17,9 kPa vacuum (Section 18)
        p_net_ul = max(p_flood + p_vacuum_ul - spec.design_pressure_mpa, 0.0)

        # Scenario 2 - earth cover plus HS-20 highway wheel load.
        p_soil = spec.soil_density_kg_m3 * G * cover / 1000.0 / 1e6
        spread_a = 250.0 + 1.15 * cover
        spread_b = 500.0 + 1.15 * cover
        p_traffic = spec.wheel_load_kn * 1000.0 * 1.3 / (spread_a * spread_b)
        p_net_earth = max(p_soil + p_traffic - spec.design_pressure_mpa, 0.0)

        p_net_underground = max(p_net_ul, p_net_earth)
        p_ext = max(p_ext, p_net_underground)
        uplift_n = 9810.0 * (_segment_area(R, min(water_height, D)) * L / 1e9)  # N
        assumptions.append(
            "Underground installation is checked for two scenarios, both of "
            "which must be satisfied: (1) UL 1316 Section 18 flooding - burial "
            f"depth {cover:.0f} mm, water to grade ({p_flood:.5f} N/mm² at the "
            f"invert) plus {p_vacuum_ul:.4f} N/mm² vacuum; (2) earth cover "
            f"({p_soil:.5f} N/mm²) plus HS-20 wheel load {spec.wheel_load_kn:g} kN "
            f"spread at 1,15x depth with 30 % impact ({p_traffic:.5f} N/mm²). "
            "UL 1316 specifies qualification tests; the loads are checked here "
            "with the EN 13121-3 resistance equations."
        )
    q_hoop = p_bottom * D / 2.0

    # Weights and the beam load (h = 0 in Eq 109).
    mass_shell = _mass_per_m2(shell_lam) * math.pi * D * L / 1e6  # kg
    mass_liquid = rho * capacity_l / 1000.0
    W = (mass_shell + mass_liquid) * G  # N
    W1 = W / 2.0  # per saddle
    w = W / L  # N/mm

    fully_supported = spec.horizontal_support == "full"
    if fully_supported:
        assumptions.append(
            "Fully supported horizontal shell (10.11.4): no beam or saddle checks "
            "are performed; the shell is designed for pressure, buckling and minimum "
            "thickness only."
        )

    # Longitudinal moments, Eq 107/108.
    if fully_supported:
        M1 = M2 = 0.0
    else:
        M1 = -(w / 4.0) * (D**2 / 4.0 - 2.0 * A**2)
        M2 = (w / 8.0) * (L**2 + D**2 / 2.0 - 4.0 * L * A)

    # Axial unit loads, Eq 110-114.
    qx_p = p_bottom * D / 4.0
    qx1 = qx_p - 4.0 * M2 / (math.pi * D**2)
    qx2 = qx_p + 4.0 * M2 / (math.pi * D**2)
    if fully_supported or A <= D / 4.0:
        K1 = K2 = 1.0
    else:
        K1 = _interp({k: v[0] for k, v in _TABLE13.items()}, theta)
        K2 = _interp({k: v[1] for k, v in _TABLE13.items()}, theta)
    qx3 = qx_p - 4.0 * M1 / (K1 * math.pi * D**2)
    qx4 = qx_p + 4.0 * M1 / (K2 * math.pi * D**2)

    checks: list[CheckResult] = [
        check("HZ-HOOP", "Circumferential membrane strength", "10.2.1 / Eq 11",
              q_hoop, cap_hoop, "N/mm", section="Shell",
              details=f"p_bottom = {p_bottom:.4f} N/mm²", greater_or_equal=False,
              equation="qφ = pD · D / 2 ≤ all.Uφ"),
        check("HZ-AXL-MID", "Axial unit load at mid-span (top/bottom)",
              "10.11.2.3 / Eq 111-112", max(abs(qx1), abs(qx2)), cap_axial, "N/mm",
              section="Shell", details=f"qx1 = {qx1:.3f}, qx2 = {qx2:.3f} N/mm",
              greater_or_equal=False, equation="qx1,2 = pD·D/4 ∓ 4·M2/(π·D²) ≤ all.Ux"),
    ]
    if not fully_supported:
        checks.append(
            check("HZ-AXL-SADDLE", "Axial unit load at the saddle (top/bottom)",
                  "10.11.2.4 / Eq 113-114", max(abs(qx3), abs(qx4)), cap_axial, "N/mm",
                  section="Shell",
                  details=f"K1 = {K1:.3f}, K2 = {K2:.3f}, qx3 = {qx3:.3f}, qx4 = {qx4:.3f} N/mm",
                  greater_or_equal=False,
                  equation="qx3,4 = pD·D/4 ∓ 4·M1/(K1,2·π·D²) ≤ all.Ux")
        )

    if underground:
        resisting_n = mass_shell * G + spec.anchor_capacity_kn * 1000.0
        checks.append(
            check(
                "UG-UPLIFT",
                "Resistance to buoyancy with an empty tank",
                "UL 1316 installation / buoyancy",
                resisting_n,
                uplift_n,
                "N",
                section="Shell",
                details=(
                    f"tank weight {mass_shell * G:.0f} N + anchor "
                    f"{spec.anchor_capacity_kn * 1000:.0f} N vs uplift {uplift_n:.0f} N"
                ),
                equation="Wtank + Wanchor ≥ γw · Vdisplaced",
            )
        )

    # Stability, Eq 115/116.
    e_hoop_b = shell_lam.directions["hoop"]["flexural_modulus_n_mm2"]
    e_ax = shell_lam.directions["axial"]["flexural_modulus_n_mm2"]
    k_buckle = 0.84 / (1.0 + D / (200.0 * t))
    uc = k_buckle * math.sqrt(e_hoop_b * e_ax) * t**2 / D
    qx_compression = max(0.0, -min(qx1, qx2, qx3, qx4))
    if p_ext > 0:
        qx_compression += p_ext * D / 4.0
    if qx_compression > 0:
        checks.append(
            check("HZ-BUCK-AX", "Shell axial buckling at the supports",
                  "10.11.2.5 / Eq 18, 115", uc / qx_compression, factors.f_buckling,
                  "-", section="Shell", details=f"u_c={uc:.3f}, qx={qx_compression:.3f} N/mm",
                  equation="uc = k·√(Eφb·Ex)·t²/D ; uc/qx ≥ F")
        )
    if p_ext > 0:
        ls = L
        if ls <= 6.0 * D:
            pc = 2.40 * (e_hoop_b**3 * e_ax) ** 0.25 * (D / ls) * (t / D) ** 2.5
        else:
            pc = 2.1 * e_hoop_b * (t / D) ** 3
        checks.append(
            check("HZ-BUCK-RAD", "Circumferential buckling under external pressure",
                  "10.3.3 / Eq 21-22", pc / p_ext, factors.f_buckling, "-",
                  section="Shell", details=f"p_c={pc:.4f}, p_ext={p_ext:.4f} N/mm²",
                  equation="pc = 2,40·⁴√(Eφb³·Ex)·(D/LS)·(t/D)^2,5 ; pc/pD ≥ F")
        )
        if underground:
            for check_id, label, pressure, clause in (
                (
                    "UG-UL1316-BUCK",
                    "External pressure + vacuum (UL 1316 §18)",
                    p_net_ul,
                    "UL 1316 §18 / 10.3.3",
                ),
                (
                    "UG-EARTH-BUCK",
                    "Earth cover + HS-20 wheel load",
                    p_net_earth,
                    "Site loading / 10.3.3",
                ),
            ):
                checks.append(
                    check(
                        check_id,
                        f"Buckling – {label}",
                        clause,
                        pc / pressure if pressure else math.inf,
                        factors.f_buckling,
                        "-",
                        section="Shell",
                        details=f"p = {pressure:.5f} N/mm², pc = {pc:.4f} N/mm²",
                        equation="pc / p ≥ F",
                    )
                )
        lhs = (qx_compression * factors.f_buckling / uc) ** 1.25 if uc else 0.0
        lhs += (p_ext * factors.f_buckling / pc) ** 1.25 if pc else 0.0
        checks.append(
            check("HZ-BUCK-COMB", "Combined axial and radial buckling",
                  "10.3.4 / Eq 23", lhs, 1.0, "-", section="Shell",
                  greater_or_equal=False,
                  equation="(qx·F/uc)^1,25 + (pD·F/pc)^1,25 ≤ 1")
        )

    if not fully_supported:
        # Shear at the saddle, Eq 117-119.
        if A < D / 4.0:
            k3_value = _interp({k: v[1] for k, v in _TABLE14.items()}, theta)
        else:
            k3_value = _interp({k: v[0] for k, v in _TABLE14.items()}, theta)
        Q = W1 * (L - 2.0 * A) / (4.0 * L)
        tau_max = 2.0 * k3_value * W1 / (D * t) * (L - 2.0 * A) / L  # Eq 118
        tau_allow = 50.0 / factors.k_tension  # Eq 119
        checks.append(
            check("HZ-SHEAR", "Shear stress in the shell at the saddle",
                  "10.11.2.6 / Eq 117-119", tau_max, tau_allow, "N/mm²",
                  section="Shell", details=f"K3 = {k3_value:.3f}, Q = {Q:.1f} N",
                  greater_or_equal=False, equation="τmax = 2·K3·W1/(D·t)·(L−2A)/(L+4h/3) ≤ 50/K")
        )

        # Circumferential load at the saddle, Eq 121.
        k5 = _interp(_TABLE15, theta)
        q_phi5 = k5 * W1 / (b1 + 10.0 * t)
        checks.append(
            check("HZ-SADDLE-HOOP", "Circumferential unit load at the saddle",
                  "10.11.2.8 / Eq 121", q_phi5, cap_hoop, "N/mm", section="Saddle",
                  details=f"K5 = {k5:.3f}, b1 = {b1:g} mm",
                  greater_or_equal=False, equation="qφ5 = K5 · W1 / (b1 + 10·t) ≤ all.Uφ")
        )

        # Horn of the saddle, Eq 122-127.
        ratio = 2.0 * A / D
        if ratio < 0.5:
            k6 = _interp(_TABLE16["lt0.5"], theta)
        elif ratio >= 1.0:
            k6 = _interp(_TABLE16["ge1.0"], theta)
        else:
            k6 = _interp(_TABLE16["lt0.5"], theta) + (
                _interp(_TABLE16["ge1.0"], theta) - _interp(_TABLE16["lt0.5"], theta)
            ) * (ratio - 0.5) / 0.5
        if L >= 4.0 * D:
            q6 = -(W1 / (4.0 * (b1 + 10.0 * t))) - 1.5 * k6 * W1 / t  # Eq 126
            equation_horn = "q6 = −W1/(4·(b1+10t)) − 3/2·K6·W1/t"
        else:
            q6 = -(W1 / (4.0 * (b1 + 10.0 * t))) - 6.0 * k6 * W1 * D / (L * t)  # Eq 127
            equation_horn = "q6 = −W1/(4·(b1+10t)) − 6·K6·W1·D/(L·t)"
        checks.append(
            check("HZ-HORN", "Circumferential unit load at the saddle horn",
                  "10.11.2.9 / Eq 122-127", abs(q6), cap_hoop, "N/mm", section="Saddle",
                  details=f"K6 = {k6:.4f}, 2A/D = {ratio:.2f}", greater_or_equal=False,
                  equation=equation_horn + " ≤ all.Uφ")
        )
    checks.append(
        check("HZ-TMIN", "Minimum shell laminate thickness", "8.5", t,
              standards.MIN_LAMINATE_THICKNESS_MM, "mm", section="Shell",
              equation="t ≥ 3 mm")
    )
    checks.append(_symmetry_check("Shell", shell_layers))
    checks.append(_sequence_check("Shell", shell_layers))

    # Ends: each end is a separate section with its own type and laminate.
    p_end = max(p_bottom, p_ext)
    end_sections: list[SectionResult] = []
    end_checks: list[CheckResult] = []
    for index, end_type in ((1, spec.end1_type), (2, spec.end2_type)):
        end_layers = spec.end_layers(index)
        end_name = f"End {index} – {end_type}"
        end_lam = build_laminate(
            end_name, end_layers, resins, factors.k_tension, resin_cap, liner_cap
        )
        t_end = end_lam.thickness_mm
        cap_end = end_lam.directions["hoop"]["allowable_unit_load"]
        e_b_end = end_lam.directions["hoop"]["flexural_modulus_n_mm2"]
        head_height = 0.0
        crown = None
        if end_type == "flat":
            md = 0.03125 * p_end * D**2  # Eq 92
            u_comp = (
                end_lam.allowable_unit_load / end_lam.glass_mass_kg_m2
                if end_lam.glass_mass_kg_m2
                else 0.0
            )
            tg_comp = (
                end_lam.thickness_mm / end_lam.glass_mass_kg_m2
                if end_lam.glass_mass_kg_m2
                else 0.0
            )
            m_required = (
                math.sqrt(6.0 * md / (u_comp * tg_comp))
                if u_comp * tg_comp > 0
                else math.inf
            )
            t_min_end = (0.01066 * p_end * D**4 / (1.5 * e_b_end)) ** 0.25  # Eq 97
            applied = md
            area = _area_disc(D)
            volume_l = area * t_end
            checks_i = [
                check(
                    f"END{index}-MOMENT",
                    "Required reinforcement for flat end bending",
                    "10.9.6.1 / Eq 92, 96",
                    end_lam.glass_mass_kg_m2,
                    m_required,
                    "kg/m2",
                    section=end_name,
                    greater_or_equal=True,
                    equation="MD = β1·pD·dp² ; mreq = √(6·MD/(ucomp·tg,comp)) ≤ msupplied",
                ),
                check(
                    f"END{index}-DEFL",
                    "Deflection-limited minimum end thickness",
                    "10.9.6.3 / Eq 97",
                    t_end,
                    t_min_end,
                    "mm",
                    section=end_name,
                    equation="tmin = (α1·pD·dp⁴/(1,5·Eb))^0,25 ≤ t",
                ),
            ]
        else:
            if end_type == "hemispherical":
                crown = D / 2.0
                head_height = D / 2.0
            elif end_type == "torispherical":
                crown = D
                if r < D / 2.0:
                    head_height = crown - math.sqrt(
                        (crown - r) ** 2 - (D / 2.0 - r) ** 2
                    )
                else:
                    head_height = 0.2 * D
            else:  # ellipsoidal, 2:1
                crown = D
                head_height = D / 4.0
            kd = _kd_torispherical(
                head_height / D, t_end / D, crown_equals_d=(end_type != "hemispherical")
            )
            qk = p_end * D * kd / 2.0  # Eq 38, knuckle region
            qp = 0.6 * p_end * crown  # Eq 39, crown region
            applied = max(qk, qp)
            volume_l = (2.0 / 3.0) * math.pi * R**2 * head_height / 1e6
            if end_type == "hemispherical":
                area = 2.0 * math.pi * R**2 / 1e6
            elif end_type == "ellipsoidal":
                area = _area_torispherical(D, D, D / 6.0)
            else:
                area = _area_torispherical(D, crown, r)
            checks_i = [
                check(
                    f"END{index}-MEMBRANE",
                    f"Unit load in the {end_type} end (crown and knuckle)",
                    "10.5.2 / Eq 38-39",
                    applied,
                    cap_end,
                    "N/mm",
                    section=end_name,
                    details=f"Kd = {kd:.2f}, h_i/D = {head_height / D:.3f}",
                    greater_or_equal=False,
                    equation="qk,p = pD·D·Kd/2 ; qp = 0,6·pD·R",
                )
            ]
            if p_ext > 0:
                pc_end = 0.242 * e_b_end * (t_end / crown) ** 2  # Eq 41
                checks_i.append(
                    check(
                        f"END{index}-BUCK",
                        "Buckling of the end under external pressure",
                        "10.5.3 / Eq 41",
                        pc_end / p_ext,
                        factors.f_buckling,
                        "-",
                        section=end_name,
                        details=f"p_c = {pc_end:.4f} N/mm², p_ext = {p_ext:.4f} N/mm²",
                        equation="pc = 0,242·Eb·(t/R)² ; pc/pD ≥ F",
                    )
                )
        checks_i.extend(
            [
                check(
                    f"END{index}-TMIN",
                    "Minimum end laminate thickness",
                    "8.5",
                    t_end,
                    standards.MIN_LAMINATE_THICKNESS_MM,
                    "mm",
                    section=end_name,
                    equation="t ≥ 3 mm",
                ),
                _symmetry_check(end_name, end_layers),
                _sequence_check(end_name, end_layers),
            ]
        )
        end_checks.extend(checks_i)
        end_sections.append(
            SectionResult(
                name=end_name,
                kind="top",
                area_m2=area,
                laminate=end_lam,
                applied_unit_load=applied,
                checks=checks_i,
                volume_l=volume_l,
                parameters={
                    "shape": end_type,
                    "diameter_mm": D,
                    "head_height_mm": head_height,
                    "crown_radius_mm": crown if crown is not None else "–",
                },
            )
        )

    sections = [
        SectionResult(
            name="Shell",
            kind="shell",
            area_m2=math.pi * D * L / 1e6,
            laminate=shell_lam,
            applied_unit_load=max(q_hoop, abs(qx2), abs(qx4)),
            checks=checks,
            volume_l=math.pi * R**2 * L / 1e6,
            capacity_volume_l=capacity_l,
            max_capacity_volume_l=math.pi * R**2 * L / 1e6,
            holds_liquid=True,
            parameters={
                "shape": "horizontal cylinder",
                "support": "fully supported" if fully_supported else "two saddles",
                "diameter_mm": D,
                "length_mm": L,
                "saddle_distance_mm": A,
                "fill_height_mm": fill,
                "underground": underground,
                "burial_depth_mm": spec.burial_depth_mm if underground else None,
                "net_external_pressure_n_mm2": p_net_underground,
                "ul1316_external_pressure_n_mm2": p_net_ul,
                "earth_traffic_pressure_n_mm2": p_net_earth,
            },
        ),
        *end_sections,
    ]
    all_checks = checks + end_checks

    capacity_total = capacity_l
    desired_capacity_l = spec.desired_capacity_l or 0.0
    all_checks.append(
        check("GLOBAL-CAPACITY", "Tank liquid capacity is at least the desired capacity",
              "Design requirement / 10.6 geometry", capacity_total, desired_capacity_l,
              "L", section="Global",
              details=f"fill height {fill:.0f} mm, capacity {capacity_total:.0f} L",
              equation="Vactual = Σ capacity volumes ≥ Vdesired")
    )
    all_checks.append(
        check("GLOBAL-HDT", "Resin HDT vs design temperature", "7.2",
              factors.hdt_actual_c, factors.hdt_required_c, "C", section="Global",
              equation="HDT ≥ TS + 20 °C (TS ≤ 60 °C) ; HDT ≥ TS + 40 °C (TS > 60 °C)")
    )

    populate_section_masses(sections)
    weight = weight_summary(sections, mass_liquid, G)

    design = {
        "geometry": {
            "diameter_mm": D,
            "shell_height_mm": L,
            "length_mm": L,
            "saddle_distance_mm": A,
            "saddle_angle_deg": theta,
            "saddle_width_mm": b1,
            "fill_height_mm": fill,
            "liquid_level_mm": fill,
            "desired_capacity_l": spec.desired_capacity_l,
        },
        "pressures_n_mm2": {
            "hydrostatic": liquid_pressure_n_mm2(rho, fill),
            "internal_design": p_bottom,
            "external": p_ext,
        },
        "loads": {
            "q_hoop_n_mm": q_hoop,
            "qx_pressure_n_mm": qx_p,
            "qx_from_moment_n_mm": 4.0 * M2 / (math.pi * D**2),
            "qx_weight_n_mm": 0.0,
            "total_weight_n": W,
            "weight_per_saddle_n": W1,
            "line_load_n_mm": w,
            "moment_support_n_mm": M1,
            "moment_midspan_n_mm": M2,
            "qx_midspan_top": qx1,
            "qx_midspan_bottom": qx2,
            "qx_saddle_top": qx3,
            "qx_saddle_bottom": qx4,
        },
        "capacity": {"total_l": capacity_total, "total_m3": capacity_total / 1000.0},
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
