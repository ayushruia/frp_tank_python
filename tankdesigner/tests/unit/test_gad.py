from tankdesigner.gad import render_gad
from tankdesigner.service import default_spec, run_design


def _gad(spec=None):
    spec = spec or default_spec()
    result = run_design(spec, include_pricing=False)
    return spec, result.gad_svg


def test_gad_is_svg_with_views():
    _, svg = _gad()
    assert svg.startswith("<svg")
    assert svg.rstrip().endswith("</svg>")
    assert "SIDE ELEVATION" in svg
    assert "PLAN VIEW" in svg
    assert "GENERAL ARRANGEMENT DRAWING" in svg


def test_gad_dimensions_and_labels():
    spec, svg = _gad()
    assert f"Ø{spec.diameter_mm:g} mm" in svg
    assert f"H = {spec.shell_height_mm:g} mm" in svg
    assert "KNUCKLE" in svg
    assert "SHELL" in svg


def test_gad_escapes_project_name():
    spec = default_spec()
    spec.project.name = "Tank <A> & B"
    _, svg = _gad(spec)
    assert "Tank &lt;A&gt; &amp; B" in svg
    assert "Tank <A> & B" not in svg


def test_gad_open_top_uses_rim():
    spec = default_spec()
    spec.top_type = "open"
    _, svg = _gad(spec)
    assert "TOP COVER" not in svg


def test_gad_flat_cover_label():
    spec = default_spec()
    spec.top_type = "flat_cover"
    spec.sections["top"] = spec.sections["top"]
    _, svg = _gad(spec)
    assert "TOP COVER" in svg


def test_gad_cone_top_callout():
    spec = default_spec()
    spec.top_type = "cone"
    spec.cone_slope_deg = 15.0
    _, svg = _gad(spec)
    assert "CONE TOP 15°" in svg


def test_gad_distinguishes_ring_positions():
    from tankdesigner.models import ExtraSection, Layer

    spec = default_spec()
    spec.extra_sections.append(
        ExtraSection(
            name="Top ring",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=4)],
            ring_position="top_edge",
        )
    )
    _, svg = _gad(spec)
    assert "RINGS: 1 top edge" in svg

    spec.extra_sections[0].ring_position = "intermediate"
    _, svg = _gad(spec)
    assert "RINGS: 1 intermediate" in svg


def test_gad_horizontal_tank():
    spec = default_spec()
    spec.tank_type = "horizontal"
    spec.top_type = "flat_cover"
    _, svg = _gad(spec)
    assert "HORIZONTAL TANK" in svg
    assert "END VIEW" in svg


def test_gad_rectangular_tank():
    spec = default_spec()
    spec.tank_type = "rectangular"
    _, svg = _gad(spec)
    assert "RECTANGULAR TANK" in svg
    assert "PLAN" in svg
