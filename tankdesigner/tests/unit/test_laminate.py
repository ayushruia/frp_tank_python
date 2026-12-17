import math

import pytest

from tankdesigner.laminate import (
    build_laminate,
    fw_a5_row,
    lamina_properties,
    lamina_thickness_mm,
    major_reinforcement,
)
from tankdesigner.models import Layer, ResinSystem

RESIN = ResinSystem(kind="polyester", density_kg_m3=1200.0, hdt_c=70.0, elongation_at_break_pct=2.5)


def test_lamina_thickness_csm_450():
    # t = 1000 * (1/2560 + 70/(30*1200)) * 0.45 mm
    expected = 1000 * (1 / 2560 + 70 / (30 * 1200)) * 0.45
    assert lamina_thickness_mm(0.45, 30.0, 1200.0) == pytest.approx(expected)
    assert expected == pytest.approx(1.0508, abs=1e-3)


def test_lamina_thickness_scales_linearly_with_mass():
    t1 = lamina_thickness_mm(0.45, 30.0, 1200.0)
    t2 = lamina_thickness_mm(0.90, 30.0, 1200.0)
    assert t2 == pytest.approx(2 * t1)


def test_lamina_thickness_rejects_bad_glass_content():
    with pytest.raises(ValueError):
        lamina_thickness_mm(0.45, 0.0, 1200.0)


def test_csm_properties_polyester():
    layer = Layer("CSM", 0.45)
    assert lamina_properties(layer, "polyester", "hoop") == (200.0, 14000.0)
    assert lamina_properties(layer, "polyester", "axial") == (200.0, 14000.0)


def test_csm_properties_furane():
    layer = Layer("CSM", 0.45)
    assert lamina_properties(layer, "furane", "hoop") == (140.0, 14000.0)


def test_wr_properties_balanced():
    layer = Layer("WR", 0.6, warp_fraction=0.5)
    utus, modulus = lamina_properties(layer, "polyester", "hoop")
    assert utus == pytest.approx(250.0)
    assert modulus == pytest.approx(16000.0)
    assert lamina_properties(layer, "polyester", "axial") == (utus, modulus)


def test_wr_properties_minimum_below_one_sixth():
    layer = Layer("WR", 0.6, warp_fraction=0.1)
    utus, modulus = lamina_properties(layer, "polyester", "hoop")
    assert utus == pytest.approx(60.0)
    assert modulus == pytest.approx(4000.0)
    # the weft direction carries the remaining 90 %
    utus_weft, modulus_weft = lamina_properties(layer, "polyester", "axial")
    assert utus_weft == pytest.approx(450.0)
    assert modulus_weft == pytest.approx(4000 + 24000 * 0.9)


def test_wr_furane_warp_coefficient():
    layer = Layer("WR", 0.6, warp_fraction=0.2)
    utus, _ = lamina_properties(layer, "furane", "hoop")
    assert utus == pytest.approx(320 * 0.2)


def test_fw_projection():
    hoop_layer = Layer("FW", 0.6, winding_angle_deg=90.0)
    assert lamina_properties(hoop_layer, "polyester", "hoop") == (500.0, 28000.0)
    assert lamina_properties(hoop_layer, "polyester", "axial") == (pytest.approx(0.0), pytest.approx(0.0))

    angled = Layer("FW", 0.6, winding_angle_deg=60.0)
    utus_hoop, x_hoop = lamina_properties(angled, "polyester", "hoop")
    utus_axial, x_axial = lamina_properties(angled, "polyester", "axial")
    assert utus_hoop == pytest.approx(500 * math.sin(math.radians(60)) ** 2)
    assert utus_axial == pytest.approx(500 * math.cos(math.radians(60)) ** 2)
    assert utus_hoop + utus_axial == pytest.approx(500)


def test_build_laminate_single_csm_layer():
    lam = build_laminate("test", [Layer("CSM", 0.45)], RESIN, design_factor_k=8.0,
                         resin_max_design_strain_pct=0.23)
    assert lam.thickness_mm == pytest.approx(1.0508, abs=1e-3)
    assert lam.glass_mass_kg_m2 == pytest.approx(0.45)
    assert lam.resin_mass_kg_m2 == pytest.approx(0.45 * 70 / 30)
    # limiting laminate strain = 100 * U/(K*X) = 100*200/(8*14000)
    assert lam.design_strain_pct == pytest.approx(100 * 200 / (8 * 14000))
    # allowable = strain fraction * X
    assert lam.allowable_unit_load == pytest.approx((0.1785714 / 100) * 6300, rel=1e-4)
    # single layer: tensile and flexural modulus coincide
    assert lam.tensile_modulus_n_mm2 == pytest.approx(lam.flexural_modulus_n_mm2, rel=1e-6)


def test_build_laminate_capacity_sums_layers():
    one = build_laminate("one", [Layer("CSM", 0.45)], RESIN, 8.0, 0.23)
    two = build_laminate("two", [Layer("CSM", 0.45, count=2)], RESIN, 8.0, 0.23)
    assert two.thickness_mm == pytest.approx(2 * one.thickness_mm)
    assert two.allowable_unit_load == pytest.approx(2 * one.allowable_unit_load)
    assert two.design_strain_pct == pytest.approx(one.design_strain_pct)


def test_cap_governs_with_large_design_factor():
    # very low K gives a high limiting strain, the resin cap 0,23 % governs
    lam = build_laminate("cap", [Layer("CSM", 0.45)], RESIN, 1.0, 0.23)
    assert lam.design_strain_pct == pytest.approx(0.23)


def test_resin_elongation_can_govern():
    weak = ResinSystem(kind="polyester", elongation_at_break_pct=1.0)
    lam = build_laminate("elong", [Layer("CSM", 0.45)], weak, 1.0, 0.9)
    assert lam.design_strain_pct == pytest.approx(0.1)


def test_laminate_rejects_empty_layers():
    with pytest.raises(ValueError):
        build_laminate("empty", [], RESIN, 8.0, 0.23)


def test_major_reinforcement_and_fw_row():
    layers = [Layer("CSM", 0.45), Layer("WR", 0.6, count=2)]
    assert major_reinforcement(layers) == "WR"
    fw = [Layer("FW", 0.6, winding_angle_deg=90)]
    assert fw_a5_row(fw) == "FW_hoop"
    fw_axial = [Layer("FW", 0.6, winding_angle_deg=20)]
    assert fw_a5_row(fw_axial) == "FW_axial"


def test_build_laminate_with_multiple_resins():
    resins = {
        "pe": ResinSystem(name="pe", kind="polyester", density_kg_m3=1200.0,
                          hdt_c=70.0, elongation_at_break_pct=2.5),
        "fu": ResinSystem(name="fu", kind="furane", density_kg_m3=1250.0,
                          hdt_c=110.0, elongation_at_break_pct=2.5),
    }
    layers = [
        Layer("CSM", 0.45, resin="pe"),
        Layer("CSM", 0.45, resin="fu"),
    ]
    lam = build_laminate("mixed", layers, resins, 8.0, 0.23)
    assert lam.thickness_mm == pytest.approx(
        lamina_thickness_mm(0.45, 30, 1200) + lamina_thickness_mm(0.45, 30, 1250)
    )
    assert [l.resin for l in lam.layers] == ["pe", "fu"]
    # the furane layer has the lower UTUS and governs the lamina strain
    assert lam.design_strain_pct == pytest.approx(100 * 140 / (8 * 14000))


def test_wr610_thickness_at_50_percent_glass():
    # WR 610 g/m2, 50 % glass, resin 1200 kg/m3 -> 0,7466 mm
    assert lamina_thickness_mm(0.610, 50.0, 1200.0) == pytest.approx(0.7466, abs=1e-3)
    # 0,8 mm corresponds to roughly 47,5 % glass content
    assert lamina_thickness_mm(0.610, 47.5, 1200.0) == pytest.approx(0.8001, abs=1e-3)


def test_surface_mat_properties_and_thickness():
    sm = Layer("SM", 0.03, glass_content_pct=100 / 11)
    assert lamina_properties(sm, "polyester", "hoop") == (200.0, 14000.0)
    # 30 g/m2 at 9,09 % glass in a 1200 kg/m3 resin -> 0,2617 mm
    assert lamina_thickness_mm(0.03, 100 / 11, 1200.0) == pytest.approx(0.2617, abs=1e-3)


def test_surface_mat_is_counted_for_major_reinforcement():
    assert major_reinforcement([Layer("SM", 0.03), Layer("CSM", 0.45)]) == "CSM"
    assert major_reinforcement([Layer("SM", 0.5), Layer("WR", 0.2)]) == "SM"
