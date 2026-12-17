import pytest

from tankdesigner.models import TankSpec
from tankdesigner.service import default_spec


def test_spec_round_trip():
    spec = default_spec()
    data = spec.to_dict()
    restored = TankSpec.from_dict(data)
    assert restored.to_dict() == data


def test_spec_validate_default_ok():
    assert default_spec().validate() == []


def test_spec_validate_reports_errors():
    spec = default_spec()
    spec.diameter_mm = 0
    spec.sections["shell"] = []
    errors = spec.validate()
    assert any("diameter" in e for e in errors)
    assert any("sections.shell" in e for e in errors)


def test_spec_validate_requires_top_for_cover():
    spec = default_spec()
    spec.top_type = "flat_cover"
    spec.sections.pop("top")
    assert any("sections.top" in e for e in spec.validate())


def test_spec_validate_unknown_a1_basis():
    spec = default_spec()
    spec.a1_basis = "nope"
    assert any("a1_basis" in e for e in spec.validate())


def test_liquid_level_derived_from_desired_capacity():
    import math

    spec = default_spec()
    spec.desired_capacity_l = None
    assert spec.liquid_level == spec.shell_height_mm
    spec.desired_capacity_l = 10000.0  # more than the geometric volume (~9425 L)
    assert spec.liquid_level == spec.shell_height_mm
    spec.desired_capacity_l = 5000.0
    assert spec.liquid_level == pytest.approx(5000.0 * 1e6 / (math.pi * 1000.0**2))


def test_from_dict_applies_defaults():
    spec = TankSpec.from_dict(
        {
            "sections": {
                "shell": [{"reinforcement": "CSM", "mass_kg_m2": 0.45}],
                "bottom": [{"reinforcement": "CSM", "mass_kg_m2": 0.45}],
            },
            "top_type": "open",
        }
    )
    assert spec.diameter_mm == 2000.0
    assert spec.resin.kind == "polyester"
    assert spec.pricing.currency == "INR"
    assert spec.sections["shell"][0].count == 1


def test_layer_post_init_normalises_reinforcement():
    from tankdesigner.models import Layer

    layer = Layer("csm", 0.45)
    assert layer.reinforcement == "CSM"


def test_multiple_resins_round_trip():
    from tankdesigner.models import ResinSystem

    spec = default_spec()
    spec.resins.append(
        ResinSystem(
            name="Furane barrier",
            kind="furane",
            density_kg_m3=1250.0,
            hdt_c=90.0,
            elongation_at_break_pct=1.5,
        )
    )
    spec.sections["shell"][0].resin = "Furane barrier"
    data = spec.to_dict()
    restored = TankSpec.from_dict(data)
    assert [r.name for r in restored.resins] == [
        "Isophthalic polyester",
        "Furane barrier",
    ]
    assert restored.sections["shell"][0].resin == "Furane barrier"
    assert restored.to_dict() == data


def test_legacy_single_resin_dict_is_accepted():
    data = default_spec().to_dict()
    data["resin"] = data.pop("resins")[0]
    spec = TankSpec.from_dict(data)
    assert len(spec.resins) == 1
    assert spec.resin.kind == "polyester"


def test_validate_flags_unknown_resin_reference():
    spec = default_spec()
    spec.sections["shell"][0].resin = "does-not-exist"
    errors = spec.validate()
    assert any("unknown resin" in e for e in errors)


def test_extra_sections_round_trip():
    from tankdesigner.models import ExtraSection, Layer

    spec = default_spec()
    spec.extra_sections.append(
        ExtraSection(
            name="Ring A",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=2)],
            count=2,
            ring_width_mm=120.0,
        )
    )
    data = spec.to_dict()
    restored = TankSpec.from_dict(data)
    assert restored.extra_sections[0].name == "Ring A"
    assert restored.extra_sections[0].kind == "stiffener_ring"
    assert restored.extra_sections[0].count == 2
    assert restored.to_dict() == data


def test_top_edge_ring_count_is_forced_to_one():
    from tankdesigner.models import ExtraSection, Layer

    spec = default_spec()
    spec.extra_sections.append(
        ExtraSection(
            name="Top ring",
            kind="stiffener_ring",
            layers=[Layer("CSM", 0.45, count=4)],
            ring_position="top_edge",
            count=3,
        )
    )
    spec.normalize()
    assert spec.extra_sections[0].count == 1


def test_legacy_bar_pressure_fields_are_converted():
    data = default_spec().to_dict()
    data["design_pressure_bar"] = 1.0
    data["vacuum_pressure_bar"] = 0.5
    data.pop("design_pressure_mpa", None)
    data.pop("vacuum_pressure_mpa", None)
    spec = TankSpec.from_dict(data)
    assert spec.design_pressure_mpa == pytest.approx(0.1)
    assert spec.vacuum_pressure_mpa == pytest.approx(0.05)
