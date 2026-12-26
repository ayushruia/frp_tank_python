import math

import pytest

from tankdesigner.models import Layer
from tankdesigner.service import default_spec, run_design


def test_default_design_is_eligible():
    result = run_design(default_spec())
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]
    assert result.pricing is not None
    assert result.gad_svg is not None


def test_design_is_deterministic():
    a = run_design(default_spec())
    b = run_design(default_spec())
    assert a.pricing.grand_total == pytest.approx(b.pricing.grand_total)
    assert [(c.check_id, c.passed) for c in a.checks] == [
        (c.check_id, c.passed) for c in b.checks
    ]


def test_pressurised_tank():
    spec = default_spec()
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = math.pi * 600**2 * 1400 / 1e6
    spec.design_pressure_mpa = 0.03
    spec.top_type = "flat_cover"
    spec.vacuum_pressure_mpa = 0.0005
    # A 1,2 m flat cover at 0,3 bar needs a substantial laminate.
    spec.sections["top"] = [Layer("CSM", 0.45, count=27, glass_content_pct=30.0)]
    result = run_design(spec)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_excessive_vacuum_fails_buckling():
    spec = default_spec()
    spec.vacuum_pressure_mpa = 0.005
    result = run_design(spec)
    assert not result.overall_pass
    assert any(
        c.check_id == "SHELL-BUCK-RAD" and not c.passed for c in result.checks
    )


def test_more_layers_improve_checks_and_price():
    weak = default_spec()
    weak.sections["shell"] = [Layer("CSM", 0.45, count=1)]
    strong = default_spec()
    strong.sections["shell"] = [Layer("CSM", 0.45, count=8)]
    weak_result = run_design(weak)
    strong_result = run_design(strong)
    assert not weak_result.overall_pass
    assert strong_result.overall_pass
    assert strong_result.pricing.grand_total > weak_result.pricing.grand_total


def test_shell_thickness_scales_with_layers():
    spec = default_spec()
    base = run_design(spec, include_pricing=False)
    spec.sections["shell"][0].count += 2
    changed = run_design(spec, include_pricing=False)
    assert changed.sections[0].laminate.thickness_mm > base.sections[0].laminate.thickness_mm


def test_wind_and_snow_are_considered():
    spec = default_spec()
    spec.top_type = "flat_cover"
    spec.wind_pressure_kn_m2 = 1.5
    spec.snow_load_kn_m2 = 0.75
    spec.top_walkable = True
    result = run_design(spec)
    assert result.design["pressures_n_mm2"]["wind"] > 0
    # a top cover exists and has its own checks
    top = next(s for s in result.sections if s.name == "Top cover")
    assert top.checks


def test_default_sections_are_symmetric():
    result = run_design(default_spec(), include_pricing=False)
    symmetry = [c for c in result.checks if c.check_id.startswith("SYM-")]
    assert symmetry
    assert all(c.passed for c in symmetry)


def test_symmetry_check_flags_asymmetric_stack():
    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45, count=1), Layer("WR", 0.6, count=3)]
    result = run_design(spec, include_pricing=False)
    sym = next(c for c in result.checks if c.check_id == "SYM-SHELL")
    assert not sym.passed
    assert sym.advisory is True
    assert "mid-plane" in sym.details


def test_auto_design_fixes_weak_shell():
    from tankdesigner.service import auto_design

    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45, count=1)]
    suggested, result, rounds = auto_design(spec)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]
    assert rounds >= 1
    assert len(suggested.sections["shell"]) > 1
    # symmetric growth: first and last layers are identical
    assert suggested.sections["shell"][0] == suggested.sections["shell"][-1] or (
        suggested.sections["shell"][0].reinforcement
        == suggested.sections["shell"][-1].reinforcement
    )


def test_auto_design_keeps_symmetry():
    from tankdesigner.service import auto_design

    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45, count=1)]
    suggested, result, _ = auto_design(spec)
    sym = next(c for c in result.checks if c.check_id == "SYM-SHELL")
    assert sym.passed


def test_default_sequences_valid():
    result = run_design(default_spec(), include_pricing=False)
    seq = [c for c in result.checks if c.check_id.startswith("SEQ-")]
    assert seq
    assert all(c.passed for c in seq)


def test_sequence_rule_rejects_consecutive_wr():
    spec = default_spec()
    spec.sections["shell"] = [
        Layer("CSM", 0.45, count=2),
        Layer("WR", 0.6, count=2),
        Layer("CSM", 0.45, count=2),
    ]
    result = run_design(spec, include_pricing=False)
    seq = next(c for c in result.checks if c.check_id == "SEQ-SHELL")
    assert not seq.passed
    assert "WR/WR" in seq.details


def test_sequence_rule_allows_fw_stack():
    spec = default_spec()
    spec.sections["shell"] = [
        Layer("CSM", 0.45, count=1),
        Layer("FW", 0.6, count=3, winding_angle_deg=90),
        Layer("CSM", 0.45, count=1),
    ]
    result = run_design(spec, include_pricing=False)
    assert next(c for c in result.checks if c.check_id == "SEQ-SHELL").passed


def test_sequence_rule_requires_csm_between_fw_and_wr():
    spec = default_spec()
    spec.sections["shell"] = [
        Layer("FW", 0.6, count=2, winding_angle_deg=90),
        Layer("WR", 0.6, count=1),
    ]
    result = run_design(spec, include_pricing=False)
    seq = next(c for c in result.checks if c.check_id == "SEQ-SHELL")
    assert not seq.passed
    assert "FW/WR" in seq.details


def test_every_check_carries_its_equation():
    result = run_design(default_spec(), include_pricing=False)
    assert all(c.equation for c in result.checks)
    hoop = next(c for c in result.checks if c.check_id == "SHELL-HOOP")
    assert "qφ" in hoop.equation and "D" in hoop.equation
    sym = next(c for c in result.checks if c.check_id == "SYM-SHELL")
    assert "layer(i)" in sym.equation


def test_cone_top_in_range_is_designed():
    spec = default_spec()
    spec.top_type = "cone"
    spec.cone_slope_deg = 15.0
    result = run_design(spec)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]
    assert any(c.check_id == "CONE-AXL" for c in result.checks)
    assert any(c.check_id == "CONE-TMIN" for c in result.checks)
    assert any(s.name == "Cone top" for s in result.sections)


def test_cone_top_out_of_range_falls_back_to_flat():
    spec = default_spec()
    spec.top_type = "cone"
    spec.cone_slope_deg = 40.0
    result = run_design(spec)
    assert any(c.check_id == "TOP-MOMENT" for c in result.checks)
    assert not any(c.check_id == "CONE-AXL" for c in result.checks)
    assert any("outside the 60–75" in a for a in result.assumptions)


def test_cone_top_reinforcement_governs_axial_check():
    spec = default_spec()
    spec.top_type = "cone"
    spec.cone_slope_deg = 15.0
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = math.pi * 600**2 * 1400 / 1e6
    spec.design_pressure_mpa = 0.02
    spec.sections["top"] = [Layer("CSM", 0.45, count=4, glass_content_pct=30.0)]
    thin = run_design(spec)
    assert not next(c for c in thin.checks if c.check_id == "CONE-AXL").passed
    spec.sections["top"] = [Layer("CSM", 0.45, count=20, glass_content_pct=30.0)]
    thick = run_design(spec)
    assert next(c for c in thick.checks if c.check_id == "CONE-AXL").passed


def test_checks_declare_comparison_direction():
    result = run_design(default_spec(), include_pricing=False)
    hoop = next(c for c in result.checks if c.check_id == "SHELL-HOOP")
    assert hoop.criterion == "≤"
    assert hoop.actual <= hoop.required
    buckling = next(c for c in result.checks if c.check_id == "SHELL-BUCK-AX")
    assert buckling.criterion == "≥"
    hdt = next(c for c in result.checks if c.check_id == "GLOBAL-HDT")
    assert hdt.criterion == "≥"


def test_default_laminates_have_surface_mat_at_both_faces():
    spec = default_spec()
    for name in ("shell", "bottom", "top", "knuckle"):
        layers = spec.sections[name]
        assert layers[0].reinforcement == "SM"
        assert layers[-1].reinforcement == "SM"
        assert layers[0].mass_kg_m2 == pytest.approx(0.03)
        assert layers[0].glass_content_pct == pytest.approx(100 / 11)


def test_design_with_surface_mat_layers():
    spec = default_spec()
    result = run_design(spec)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]
    sm_line = next(
        l
        for l in next(c for c in result.pricing.section_costs if c.section == "Shell").lines
        if l.item == "Glass – SM 30"
    )
    assert sm_line.unit_price == pytest.approx(spec.pricing.glass_price_sm_per_kg)


def test_capacity_is_sum_of_contributing_sections():
    result = run_design(default_spec(), include_pricing=False)
    shell = next(s for s in result.sections if s.name == "Shell")
    assert shell.holds_liquid is True
    assert shell.volume_l > 0
    assert result.design["capacity"]["total_l"] == pytest.approx(
        shell.capacity_volume_l
    )
    # capacity uses the liquid level, not the full shell height
    assert shell.capacity_volume_l < shell.volume_l


def test_cone_top_volume_does_not_add_capacity():
    spec = default_spec()
    spec.top_type = "cone"
    result = run_design(spec, include_pricing=False)
    cone = next(s for s in result.sections if s.name == "Cone top")
    assert cone.volume_l > 0
    assert cone.holds_liquid is False
    assert cone.capacity_volume_l == 0
    shell = next(s for s in result.sections if s.name == "Shell")
    assert result.design["capacity"]["total_l"] == pytest.approx(
        shell.capacity_volume_l
    )


def test_stiffener_ring_section():
    from tankdesigner.models import ExtraSection

    spec = default_spec()
    spec.vacuum_pressure_mpa = 0.001
    spec.extra_sections.append(
        ExtraSection(
            name="Stiffener ring 1",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=4)],
            count=1,
            ring_width_mm=120.0,
        )
    )
    result = run_design(spec)
    ring = next(s for s in result.sections if s.name == "Stiffener ring 1")
    assert ring.volume_l > 0
    assert ring.holds_liquid is False
    ring_check = next(c for c in ring.checks if c.check_id == "EXTRA1-RING")
    assert ring_check.required > 0
    base = run_design(default_spec(), include_pricing=False)
    assert result.design["capacity"]["total_l"] == pytest.approx(
        base.design["capacity"]["total_l"]
    )


def test_stiffener_ring_stiffness_scales_with_depth():
    from tankdesigner.models import ExtraSection

    def build(depth):
        spec = default_spec()
        spec.extra_sections.append(
            ExtraSection(
                name="Ring",
                kind="stiffener_ring",
                layers=[Layer("CSM", 0.45, count=4)],
                ring_width_mm=150.0,
                ring_tip_width_mm=60.0,
                ring_depth_mm=depth,
            )
        )
        result = run_design(spec, include_pricing=False)
        return next(
            c.actual
            for s in result.sections
            for c in s.checks
            if c.check_id == "EXTRA1-RING"
        )

    assert build(40) > build(20)


def test_custom_section_can_hold_liquid():
    from tankdesigner.models import ExtraSection

    spec = default_spec()
    spec.extra_sections.append(
        ExtraSection(
            name="Sump",
            kind="custom",
            layers=[Layer("CSM", 0.45, count=2)],
            area_m2=0.5,
            volume_l=200.0,
            holds_liquid=True,
        )
    )
    result = run_design(spec, include_pricing=False)
    base = run_design(default_spec(), include_pricing=False)
    assert result.design["capacity"]["total_l"] == pytest.approx(
        base.design["capacity"]["total_l"] + 200.0
    )


def test_asymmetry_is_advisory_not_blocking():
    spec = default_spec()
    # 4 CSM followed by 1 WR: valid sequence but not symmetric
    spec.sections["shell"] = [Layer("CSM", 0.45, count=4), Layer("WR", 0.61)]
    result = run_design(spec)
    sym = next(c for c in result.checks if c.check_id == "SYM-SHELL")
    assert not sym.passed
    assert sym.advisory is True
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_multiple_shell_courses():
    from tankdesigner.models import ShellCourse

    spec = default_spec()
    spec.shell_courses = [
        ShellCourse(
            height_mm=1800.0,
            layers=[
                Layer("SM", 0.03, glass_content_pct=100 / 11),
                Layer("CSM", 0.45, count=2),
                Layer("WR", 0.61),
                Layer("CSM", 0.45, count=2),
                Layer("WR", 0.61),
                Layer("CSM", 0.45, count=2),
                Layer("SM", 0.03, glass_content_pct=100 / 11),
            ],
        ),
        ShellCourse(
            height_mm=1200.0,
            layers=[
                Layer("SM", 0.03, glass_content_pct=100 / 11),
                Layer("CSM", 0.45, count=3),
                Layer("SM", 0.03, glass_content_pct=100 / 11),
            ],
        ),
    ]
    result = run_design(spec)
    shell_sections = [s for s in result.sections if s.kind == "shell"]
    assert [s.name for s in shell_sections] == ["Shell course 1", "Shell course 2"]
    bottom = next(c for c in result.checks if c.check_id == "CS1-HOOP")
    upper = next(c for c in result.checks if c.check_id == "CS2-HOOP")
    assert bottom.actual > upper.actual
    # capacity still equals the volume below the liquid level
    assert result.design["capacity"]["total_l"] == pytest.approx(
        math.pi * 1000.0**2 * 2800.0 / 1e6, rel=1e-4
    )
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_shell_courses_height_must_match():
    from tankdesigner.models import ShellCourse

    spec = default_spec()
    spec.shell_courses = [
        ShellCourse(height_mm=1000.0, layers=[Layer("CSM", 0.45)])
    ]
    errors = spec.validate()
    assert any("shell_courses heights" in e for e in errors)


def test_section_results_expose_geometry_parameters():
    result = run_design(default_spec(), include_pricing=False)
    shell = next(s for s in result.sections if s.name == "Shell")
    assert shell.parameters["diameter_mm"] == 2000.0
    assert shell.parameters["height_mm"] == 3000.0
    knuckle = next(s for s in result.sections if s.name == "Knuckle")
    assert knuckle.parameters["knuckle_radius_mm"] == 25.0
    ring_spec = default_spec()
    from tankdesigner.models import ExtraSection

    ring_spec.extra_sections.append(
        ExtraSection(name="Ring", kind="stiffener_ring", layers=[Layer("CSM", 0.45, count=4)])
    )
    ring_result = run_design(ring_spec, include_pricing=False)
    ring = next(s for s in ring_result.sections if s.name == "Ring")
    assert ring.parameters["second_moment_mm4"] > 0


def test_alternative_bottom_types_use_their_own_checks():
    for bottom_type, expected in (
        ("flat_self_supporting", "FBASE-MOMENT"),
        ("dished", "DISH-UNITLOAD"),
        ("conical", "BOTCONE-HOOP"),
    ):
        spec = default_spec()
        spec.bottom_type = bottom_type
        result = run_design(spec, include_pricing=False)
        ids = [c.check_id for c in result.checks]
        assert expected in ids, bottom_type
        assert "KNUCKLE-AXL" not in ids, bottom_type


def test_dished_bottom_parameters():
    spec = default_spec()
    spec.bottom_type = "dished"
    result = run_design(spec, include_pricing=False)
    bottom = next(s for s in result.sections if s.name == "Bottom")
    assert bottom.parameters["shape"] == "dished (torispherical)"
    assert bottom.parameters["crown_radius_mm"] == 2000.0


def test_top_edge_ring_does_not_shorten_effective_length():
    from tankdesigner.models import ExtraSection

    spec = default_spec()
    spec.vacuum_pressure_mpa = 0.001
    spec.extra_sections.append(
        ExtraSection(
            name="Ring",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=8)],
            ring_width_mm=150.0,
            ring_tip_width_mm=60.0,
            ring_depth_mm=40.0,
            ring_position="top_edge",
        )
    )
    result = run_design(spec, include_pricing=False)
    ring = next(c for c in result.checks if c.check_id == "EXTRA1-RING")
    assert "L_S = 3000" in ring.details

    spec.extra_sections[0].ring_position = "intermediate"
    result = run_design(spec, include_pricing=False)
    ring = next(c for c in result.checks if c.check_id == "EXTRA1-RING")
    assert "L_S = 1500" in ring.details


def test_section_parameters_include_shape():
    result = run_design(default_spec(), include_pricing=False)
    shell = next(s for s in result.sections if s.name == "Shell")
    assert shell.parameters["shape"] == "cylinder"
    spec = default_spec()
    spec.top_type = "cone"
    result = run_design(spec, include_pricing=False)
    cone = next(s for s in result.sections if s.name == "Cone top")
    assert cone.parameters["shape"] == "cone"


def test_top_edge_ring_is_priced():
    from tankdesigner.models import ExtraSection

    base = run_design(default_spec(), include_gad=False)
    spec = default_spec()
    spec.extra_sections.append(
        ExtraSection(
            name="Top ring",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=4)],
            ring_position="top_edge",
        )
    )
    result = run_design(spec, include_gad=False)
    assert any(c.section == "Top ring" for c in result.pricing.section_costs)
    assert result.pricing.grand_total > base.pricing.grand_total


def test_ring_count_includes_all_rings_for_pricing():
    from tankdesigner.models import ExtraSection

    spec = default_spec()
    spec.vacuum_pressure_mpa = 0.001
    spec.extra_sections.extend(
        [
            ExtraSection(name="Ring top", kind="stiffener_ring",
                         layers=[Layer("CSM", 0.45, count=4)], ring_position="top_edge"),
            ExtraSection(name="Ring mid", kind="stiffener_ring",
                         layers=[Layer("CSM", 0.45, count=4)], ring_position="intermediate"),
        ]
    )
    result = run_design(spec, include_gad=False)
    names = {c.section for c in result.pricing.section_costs}
    assert {"Ring top", "Ring mid"} <= names
    # only the intermediate ring shortens the buckling span
    ring = next(c for c in result.checks if c.check_id == "EXTRA2-RING")
    assert "L_S = 1500" in ring.details


def test_capacity_check_passes_for_default():
    result = run_design(default_spec(), include_pricing=False)
    cap = next(c for c in result.checks if c.check_id == "GLOBAL-CAPACITY")
    assert cap.passed
    assert cap.required == pytest.approx(8796.5, rel=1e-6)


def test_capacity_check_fails_when_desired_exceeds_tank():
    spec = default_spec()
    spec.desired_capacity_l = 20000.0  # geometric volume is ~9425 L
    result = run_design(spec, include_pricing=False)
    cap = next(c for c in result.checks if c.check_id == "GLOBAL-CAPACITY")
    assert not cap.passed
    assert not result.overall_pass


def test_horizontal_tank_design():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.top_type = "flat_cover"
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 1000.0
    spec.sections["top"] = [Layer("CSM", 0.45, count=14, glass_content_pct=30.0)]
    result = run_design(spec)
    ids = [c.check_id for c in result.checks]
    assert "HZ-HORN" in ids
    assert "HZ-SADDLE-HOOP" in ids
    assert "GLOBAL-CAPACITY" in ids
    assert result.sections[0].parameters["shape"] == "horizontal cylinder"
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_rectangular_tank_design():
    spec = default_spec()
    spec.tank_type = "rectangular"
    spec.top_type = "open"
    spec.diameter_mm = 1200.0
    spec.width_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 2000.0
    spec.sections["shell"] = [
        Layer("SM", 0.03, glass_content_pct=100 / 11),
        Layer("CSM", 0.45, count=25),
        Layer("SM", 0.03, glass_content_pct=100 / 11),
    ]
    result = run_design(spec)
    assert any(c.check_id == "RECT-WALL-MOMENT" for c in result.checks)
    assert result.design["capacity"]["total_l"] == pytest.approx(2000.0)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_invalid_tank_type():
    spec = default_spec()
    spec.tank_type = "spherical"
    assert any("tank_type" in e for e in spec.validate())


def test_horizontal_fully_supported():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.horizontal_support = "full"
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 1000.0
    spec.sections["top"] = [Layer("CSM", 0.45, count=14, glass_content_pct=30.0)]
    result = run_design(spec)
    ids = [c.check_id for c in result.checks]
    assert "HZ-SADDLE-HOOP" not in ids
    assert "HZ-HORN" not in ids
    assert "HZ-HOOP" in ids
    assert result.sections[0].parameters["support"] == "fully supported"
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_underground_horizontal_tank():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.underground = True
    spec.burial_depth_mm = 600.0
    spec.groundwater_depth_mm = 500.0
    spec.anchor_capacity_kn = 100.0
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 1000.0
    spec.sections["shell"] = [
        Layer("SM", 0.03, glass_content_pct=100 / 11),
        Layer("CSM", 0.45, count=22),
        Layer("SM", 0.03, glass_content_pct=100 / 11),
    ]
    spec.sections["top"] = [Layer("CSM", 0.45, count=14)]
    result = run_design(spec)
    ids = [c.check_id for c in result.checks]
    assert "UG-UPLIFT" in ids
    assert "UG-UL1316-BUCK" in ids
    assert "UG-EARTH-BUCK" in ids
    assert "HZ-BUCK-RAD" in ids
    assert any("Underground installation" in a for a in result.assumptions)
    assert any("2,13 m" in a for a in result.assumptions)  # UL minimum burial depth
    shell = next(s for s in result.sections if s.name == "Shell")
    assert shell.parameters["underground"] is True
    assert shell.parameters["net_external_pressure_n_mm2"] > 0


def test_horizontal_ends_can_differ():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.end1_type = "hemispherical"
    spec.end2_type = "flat"
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 1000.0
    spec.sections["end1"] = [
        Layer("SM", 0.03, glass_content_pct=100 / 11),
        Layer("CSM", 0.45, count=14),
        Layer("SM", 0.03, glass_content_pct=100 / 11),
    ]
    spec.sections["end2"] = [Layer("CSM", 0.45, count=55)]
    result = run_design(spec)
    ends = [s for s in result.sections if s.name.startswith("End ")]
    assert len(ends) == 2
    assert ends[0].parameters["shape"] == "hemispherical"
    assert ends[1].parameters["shape"] == "flat"
    assert any(c.check_id == "END1-MEMBRANE" for c in result.checks)
    assert any(c.check_id == "END2-MOMENT" for c in result.checks)


def test_invalid_end_type():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.end1_type = "spherical-cap"
    assert any("end1_type" in e for e in spec.validate())


def test_capacity_check_shows_actual_maximum_capacity():
    result = run_design(default_spec(), include_pricing=False)
    cap = next(c for c in result.checks if c.check_id == "GLOBAL-CAPACITY")
    assert cap.actual == pytest.approx(math.pi * 1000.0**2 * 3000.0 / 1e6)
    assert cap.required == pytest.approx(8796.5)
    assert cap.actual > cap.required


def test_total_tank_weight_vertical():
    result = run_design(default_spec(), include_pricing=False, include_gad=False)
    weight = result.design["weight"]
    # total is the sum of the section masses, glass + resin
    assert weight["total_kg"] == pytest.approx(
        sum(s.mass_kg for s in result.sections)
    )
    assert weight["glass_kg"] + weight["resin_kg"] == pytest.approx(
        weight["total_kg"]
    )
    assert weight["total_n"] == pytest.approx(weight["total_kg"] * 9.81)
    # independently: shell course area x laminate kg/m2
    shell = next(s for s in result.sections if s.name == "Shell")
    manual = shell.area_m2 * (
        shell.laminate.glass_mass_kg_m2 + shell.laminate.resin_mass_kg_m2
    )
    assert shell.mass_kg == pytest.approx(manual)
    assert shell.glass_mass_kg + shell.resin_mass_kg == pytest.approx(shell.mass_kg)
    # contents are reported separately, never in the tank weight
    assert weight["liquid_kg"] == pytest.approx(8796.5)
    assert weight["total_kg"] > 200.0  # a 2 m x 3 m GRP tank, not a few kg
    # serialised output carries the weight too
    data = result.to_dict()
    assert data["design"]["weight"]["total_kg"] == pytest.approx(weight["total_kg"])
    assert data["sections"][0]["mass_kg"] == pytest.approx(shell.mass_kg)


def test_total_tank_weight_includes_horizontal_ends():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.diameter_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 1000.0
    spec.sections["top"] = [Layer("CSM", 0.45, count=14, glass_content_pct=30.0)]
    result = run_design(spec, include_pricing=False, include_gad=False)
    weight = result.design["weight"]
    shell = next(s for s in result.sections if s.name == "Shell")
    assert weight["total_kg"] == pytest.approx(
        sum(s.mass_kg for s in result.sections)
    )
    assert weight["total_kg"] > shell.mass_kg  # ends add real mass
    assert [row["section"] for row in weight["sections"]] == [
        s.name for s in result.sections
    ]


def test_total_tank_weight_rectangular():
    spec = default_spec()
    spec.tank_type = "rectangular"
    spec.top_type = "open"
    spec.diameter_mm = 1200.0
    spec.width_mm = 1200.0
    spec.shell_height_mm = 1500.0
    spec.desired_capacity_l = 2000.0
    spec.sections["shell"] = [
        Layer("SM", 0.03, glass_content_pct=100 / 11),
        Layer("CSM", 0.45, count=25),
        Layer("SM", 0.03, glass_content_pct=100 / 11),
    ]
    result = run_design(spec, include_pricing=False, include_gad=False)
    weight = result.design["weight"]
    assert weight["total_kg"] == pytest.approx(
        sum(s.mass_kg for s in result.sections)
    )
    assert weight["liquid_kg"] == pytest.approx(2000.0)


def test_stiffener_ring_weight_uses_developed_area():
    from tankdesigner.models import ExtraSection
    from tankdesigner.ring import TrapezoidSection

    spec = default_spec()
    spec.vacuum_pressure_mpa = 0.001
    spec.extra_sections.append(
        ExtraSection(
            name="Ring mid",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=4)],
            ring_position="intermediate",
            count=2,
        )
    )
    result = run_design(spec, include_pricing=False, include_gad=False)
    ring = next(s for s in result.sections if s.kind == "stiffener_ring")
    section = TrapezoidSection(
        100.0, 60.0, 20.0, ring.laminate.thickness_mm
    )
    developed_m2 = (
        section.area_mm2 / ring.laminate.thickness_mm
        * math.pi * 2000.0 * 2 / 1e6
    )
    manual = developed_m2 * (
        ring.laminate.glass_mass_kg_m2 + ring.laminate.resin_mass_kg_m2
    )
    assert ring.mass_kg == pytest.approx(manual)
    # developed (webs + tip) is heavier than the shell footprint alone
    assert developed_m2 > ring.area_m2
