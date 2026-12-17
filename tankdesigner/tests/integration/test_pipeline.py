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
    spec.liquid_level_mm = 1400.0
    spec.design_pressure_bar = 0.3
    spec.top_type = "flat_cover"
    spec.vacuum_pressure_bar = 0.005
    # A 1,2 m flat cover at 0,3 bar needs a substantial laminate.
    spec.sections["top"] = [Layer("CSM", 0.45, count=27, glass_content_pct=30.0)]
    result = run_design(spec)
    assert result.overall_pass, [c.check_id for c in result.checks if not c.passed]


def test_excessive_vacuum_fails_buckling():
    spec = default_spec()
    spec.vacuum_pressure_bar = 0.05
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
    spec.liquid_level_mm = 1400.0
    spec.design_pressure_bar = 0.2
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
