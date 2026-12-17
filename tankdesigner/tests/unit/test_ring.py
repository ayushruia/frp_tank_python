import pytest

from tankdesigner.ring import TrapezoidSection


def test_rectangle_case_matches_rectangle_formula():
    section = TrapezoidSection(base_width_mm=100.0, tip_width_mm=100.0, depth_mm=20.0)
    assert section.area_mm2 == pytest.approx(2000.0)
    assert section.centroid_from_base_mm == pytest.approx(10.0)
    assert section.second_moment_mm4 == pytest.approx(100 * 20**3 / 12)


def test_trapezoid_properties():
    section = TrapezoidSection(base_width_mm=120.0, tip_width_mm=60.0, depth_mm=30.0)
    a, b, h = 120.0, 60.0, 30.0
    assert section.area_mm2 == pytest.approx((a + b) / 2 * h)
    assert section.centroid_from_base_mm == pytest.approx(h * (a + 2 * b) / (3 * (a + b)))
    assert section.second_moment_mm4 == pytest.approx(
        h**3 * (a**2 + 4 * a * b + b**2) / (36 * (a + b))
    )
    assert section.section_modulus_mm3 > 0


def test_trapezoid_rejects_invalid_dimensions():
    with pytest.raises(ValueError):
        TrapezoidSection(base_width_mm=0, tip_width_mm=50, depth_mm=10)
    with pytest.raises(ValueError):
        TrapezoidSection(base_width_mm=50, tip_width_mm=50, depth_mm=0)


def test_to_dict_contains_all_parameters():
    section = TrapezoidSection(100, 50, 20)
    data = section.to_dict()
    for key in (
        "area_mm2",
        "centroid_from_base_mm",
        "second_moment_mm4",
        "section_modulus_mm3",
    ):
        assert key in data
