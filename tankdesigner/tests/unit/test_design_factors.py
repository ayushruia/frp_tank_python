import pytest

from tankdesigner.design_factors import (
    a3_factor,
    a5_from_table,
    compute_design_factors,
    hdt_requirement,
)
from tankdesigner.models import Layer, ResinSystem, TankSpec
from tankdesigner.service import default_spec


def test_hdt_requirement():
    assert hdt_requirement(40) == pytest.approx(60)
    assert hdt_requirement(60) == pytest.approx(80)
    assert hdt_requirement(80) == pytest.approx(120)


def test_a3_factor_cold():
    # 1 + 0,4 * (40-20)/(70-40)
    assert a3_factor(40, 70, False) == pytest.approx(1 + 0.4 * 20 / 30)


def test_a3_factor_insulated():
    # clamped to the maximum of 1,4
    assert a3_factor(40, 70, True) == pytest.approx(1.4)
    assert a3_factor(20, 70, True) == pytest.approx(1 + 0.4 * 20 / 30)


def test_a3_factor_clamped():
    assert a3_factor(120, 45, False) == pytest.approx(1.4)
    assert a3_factor(-40, 200, False) == pytest.approx(1.0)


def test_a3_rejects_low_hdt():
    with pytest.raises(ValueError):
        a3_factor(40, 40, False)


def test_a5_table_ten_years():
    assert a5_from_table("CSM", 10, tension=True) == 2.0
    assert a5_from_table("CSM", 10, tension=False) == 2.0
    assert a5_from_table("WR", 10, tension=True) == 1.25


def test_a5_table_fifty_years():
    assert a5_from_table("CSM", 50, tension=True) == 2.4
    assert a5_from_table("WR", 50, tension=False) == 1.9


def test_a5_table_interpolation():
    assert a5_from_table("WR", 30, tension=True) == pytest.approx(1.275)


def test_a5_short_life_uses_short_term():
    assert a5_from_table("CSM", 0.1, tension=True) == pytest.approx(1.0)


def test_design_factors_default_spec():
    spec = default_spec()
    factors = compute_design_factors(spec)
    assert factors.a1 == pytest.approx(1.3)
    assert factors.a2 == pytest.approx(1.15)
    assert factors.a3 == pytest.approx(1 + 0.4 * 20 / 30)
    assert factors.a4 == 1.0
    # equal CSM/WR mass: the more conservative CSM row is used
    assert factors.a5_row == "CSM"
    # K is raised to the Table 6 minimum of 8 for basic design without D.16
    assert factors.k_tension == pytest.approx(8.0)
    assert factors.k_flexural == pytest.approx(8.0)
    expected_f = max(
        2 * 1.3 * 1.15 * (1 + 0.4 * 20 / 30) * (2.0 ** 0.5), 4.0
    )
    assert factors.f_buckling == pytest.approx(expected_f, rel=1e-3)
    assert factors.hdt_passed


def test_design_factors_test_based_a5():
    spec = default_spec()
    spec.a5_source = "test"
    spec.a5_tension = 1.3
    spec.a5_flexural = 1.4
    factors = compute_design_factors(spec)
    assert factors.a5_tension == pytest.approx(1.3)
    assert factors.a5_flexural == pytest.approx(1.4)
    assert factors.k_minimum == pytest.approx(6.0)
    assert factors.f_minimum == pytest.approx(3.0)


def test_design_factors_hdt_failure_noted():
    spec = TankSpec(
        resins=[ResinSystem(hdt_c=50)], design_temperature_c=40,
        sections={"shell": [Layer("CSM", 0.45)], "bottom": [Layer("CSM", 0.45)]},
        top_type="open",
    )
    factors = compute_design_factors(spec)
    assert not factors.hdt_passed
    assert any("HDT" in note for note in factors.notes)


def test_design_factors_use_lowest_resin_hdt():
    spec = default_spec()
    spec.resins.append(ResinSystem(name="Low HDT", hdt_c=55))
    spec.sections["shell"][0].resin = "Low HDT"
    factors = compute_design_factors(spec)
    assert factors.hdt_actual_c == 55
    assert not factors.hdt_passed
    assert any("HDT" in note for note in factors.notes)
