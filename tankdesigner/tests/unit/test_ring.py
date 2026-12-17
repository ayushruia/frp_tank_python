import pytest

from tankdesigner.ring import TrapezoidSection


def test_thin_walled_rectangle_case():
    # base = tip = b -> two webs of length h plus a tip flange of length b
    b, h, t = 100.0, 20.0, 5.0
    section = TrapezoidSection(b, b, h, t)
    area = t * (2 * h + b)
    assert section.area_mm2 == pytest.approx(area)
    centroid = (2 * t * h * (h / 2) + t * b * h) / area
    assert section.centroid_from_base_mm == pytest.approx(centroid)
    about_shell = 2 * (t * h * h**2 / 3) + t * b * h**2
    assert section.second_moment_mm4 == pytest.approx(about_shell - area * centroid**2)


def test_trapezoid_is_a_thin_membrane():
    a, b, h, t = 120.0, 60.0, 30.0, 4.0
    section = TrapezoidSection(a, b, h, t)
    web = (h**2 + ((a - b) / 2) ** 2) ** 0.5
    assert section.area_mm2 == pytest.approx(t * (2 * web + b))
    # a membrane uses far less material than the solid trapezoid
    solid_area = (a + b) / 2 * h
    assert section.area_mm2 < solid_area
    # still has meaningful stiffness
    assert section.second_moment_mm4 > 0
    assert section.section_modulus_mm3 > 0


def test_thicker_wall_increases_stiffness():
    thin = TrapezoidSection(120, 60, 30, 3.0)
    thick = TrapezoidSection(120, 60, 30, 6.0)
    assert thick.area_mm2 == pytest.approx(2 * thin.area_mm2)
    assert thick.second_moment_mm4 > thin.second_moment_mm4


def test_deeper_section_increases_second_moment():
    shallow = TrapezoidSection(120, 60, 20, 4.0)
    deep = TrapezoidSection(120, 60, 40, 4.0)
    assert deep.second_moment_mm4 > shallow.second_moment_mm4


def test_trapezoid_rejects_invalid_dimensions():
    with pytest.raises(ValueError):
        TrapezoidSection(base_width_mm=0, tip_width_mm=50, depth_mm=10, wall_thickness_mm=4)
    with pytest.raises(ValueError):
        TrapezoidSection(base_width_mm=50, tip_width_mm=50, depth_mm=0, wall_thickness_mm=4)
    with pytest.raises(ValueError):
        TrapezoidSection(base_width_mm=50, tip_width_mm=50, depth_mm=10, wall_thickness_mm=0)


def test_to_dict_contains_all_parameters():
    section = TrapezoidSection(100, 50, 20, 5)
    data = section.to_dict()
    for key in (
        "wall_thickness_mm",
        "area_mm2",
        "centroid_from_base_mm",
        "second_moment_mm4",
        "section_modulus_mm3",
    ):
        assert key in data
