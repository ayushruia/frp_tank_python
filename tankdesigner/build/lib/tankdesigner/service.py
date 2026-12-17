"""Orchestration: run the full design/validation/pricing pipeline."""

from __future__ import annotations

import copy

from . import STANDARD_EDITION
from .design import design_tank
from .gad import render_gad
from .models import (
    Accessory,
    DesignResult,
    Layer,
    PricingInput,
    ProjectInfo,
    ResinSystem,
    TankSpec,
)
from .pricing import price_design


class SpecError(ValueError):
    """Raised when the input specification fails validation."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid tank specification: " + "; ".join(errors))


def run_design(
    spec: TankSpec,
    include_pricing: bool = True,
    include_gad: bool = True,
) -> DesignResult:
    spec.normalize()
    errors = spec.validate()
    if errors:
        raise SpecError(errors)

    if spec.tank_type == "horizontal":
        from .horizontal import design_horizontal

        output = design_horizontal(spec)
    elif spec.tank_type == "rectangular":
        from .rectangular import design_rectangular

        output = design_rectangular(spec)
    else:
        output = design_tank(spec)
    pricing = price_design(spec, output.sections) if include_pricing else None
    gad = render_gad(spec, output.sections) if include_gad else None
    overall_pass = all(check.passed for check in output.checks if not check.advisory)

    return DesignResult(
        spec=spec,
        standard_edition=STANDARD_EDITION,
        design=output.design,
        sections=output.sections,
        checks=output.checks,
        overall_pass=overall_pass,
        assumptions=output.assumptions,
        pricing=pricing,
        gad_svg=gad,
    )


_AUTO_SECTION_KEYS = {
    "Shell": "shell",
    "Side walls": "shell",
    "Bottom": "bottom",
    "Knuckle": "knuckle",
    "Top cover": "top",
    "End 1": "end1",
    "End 2": "end2",
}


def _auto_key(section_name: str) -> str | None:
    """Map a check's section label to the spec section to thicken."""
    for label, key in _AUTO_SECTION_KEYS.items():
        if section_name.startswith(label):
            return key
    return None


def _can_be_adjacent(outer: str, candidate: str) -> bool:
    """Lay-up rule: CSM binds; only FW may follow FW directly."""
    return outer == "CSM" or candidate == "CSM" or (outer == "FW" and candidate == "FW")


def _grow_symmetric(layers: list[Layer]) -> list[Layer]:
    """Add one layer at each face so the stack stays symmetrical (8.5)
    and the CSM binding sequence stays valid."""
    if not layers:
        return [Layer("CSM", 0.45, glass_content_pct=30.0)]
    template = max(layers, key=lambda layer: layer.mass_kg_m2 * layer.count)
    if not (
        _can_be_adjacent(layers[0].reinforcement, template.reinforcement)
        and _can_be_adjacent(layers[-1].reinforcement, template.reinforcement)
    ):
        template = Layer("CSM", 0.45, glass_content_pct=30.0)
    extra = Layer(
        reinforcement=template.reinforcement,
        mass_kg_m2=template.mass_kg_m2,
        count=1,
        glass_content_pct=template.glass_content_pct,
        orientation=template.orientation,
        winding_angle_deg=template.winding_angle_deg,
        warp_fraction=template.warp_fraction,
        resin=template.resin,
    )
    return [extra, *layers, extra]


def auto_design(
    spec: TankSpec, max_rounds: int = 40
) -> tuple[TankSpec, DesignResult, int]:
    """Assisted design: thicken failing sections until every check passes.

    Each round adds one layer to both faces of every section with a failed
    check.  Returns the suggested specification, its design result and the
    number of rounds used.  Sections that cannot be fixed by thickening
    (e.g. an HDT failure) stop the loop.
    """
    current = copy.deepcopy(spec)
    result = run_design(current)
    rounds = 0
    while not result.overall_pass and rounds < max_rounds:
        failed_sections = {
            c.section for c in result.checks if not c.passed and not c.advisory
        }
        changed = False
        keys = {_auto_key(name) for name in failed_sections}
        for key in keys:
            if key and current.sections.get(key):
                current.sections[key] = _grow_symmetric(current.sections[key])
                changed = True
        if not changed:
            break
        rounds += 1
        result = run_design(current)
    return current, result, rounds


def default_spec() -> TankSpec:
    """A complete, runnable example: 2 m x 3 m open water tank."""
    return TankSpec(
        project=ProjectInfo(
            name="Vertical GRP Storage Tank – 20 m³",
            customer="Example Customer Ltd.",
            vendor="Example GRP Fabrication Works",
            location="Workshop, Unit 4",
            document_no="FRP-TD-2026-001",
            revision="0",
            date="",
            prepared_by="Design Engineering",
            checked_by="Quality",
        ),
        diameter_mm=2000.0,
        shell_height_mm=3000.0,
        bottom_type="flat_supported",
        top_type="open",
        knuckle_radius_mm=25.0,
        design_pressure_mpa=0.0,
        vacuum_pressure_mpa=0.0,
        liquid_density_kg_m3=1000.0,
        desired_capacity_l=8796.5,
        design_temperature_c=40.0,
        chemical_factor_a2=1.15,
        design_method="basic",
        a1_basis="sample_laminates_basic",
        a5_source="table",
        design_life_years=10.0,
        resins=[
            ResinSystem(
                name="Isophthalic polyester",
                kind="polyester",
                density_kg_m3=1200.0,
                hdt_c=70.0,
                elongation_at_break_pct=2.5,
            )
        ],
        sections={
            "shell": [
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
                Layer("CSM", 0.45, count=2, glass_content_pct=30.0),
                Layer("WR", 0.61, count=1, glass_content_pct=50.0, warp_fraction=0.5),
                Layer("CSM", 0.45, count=1, glass_content_pct=30.0),
                Layer("WR", 0.61, count=1, glass_content_pct=50.0, warp_fraction=0.5),
                Layer("CSM", 0.45, count=1, glass_content_pct=30.0),
                Layer("WR", 0.61, count=1, glass_content_pct=50.0, warp_fraction=0.5),
                Layer("CSM", 0.45, count=2, glass_content_pct=30.0),
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
            ],
            "bottom": [
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
                Layer("CSM", 0.45, count=2, glass_content_pct=30.0),
                Layer("WR", 0.61, count=1, glass_content_pct=50.0, warp_fraction=0.5),
                Layer("CSM", 0.45, count=2, glass_content_pct=30.0),
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
            ],
            "top": [
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
                Layer("CSM", 0.45, count=4, glass_content_pct=30.0),
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
            ],
            "knuckle": [
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
                Layer("CSM", 0.45, count=5, glass_content_pct=30.0),
                Layer("SM", 0.03, count=1, glass_content_pct=100.0 / 11.0),
            ],
        },
        accessories=[
            Accessory("Ladder with safety cage", 1, 25000.0),
            Accessory("Manhole cover DN 500", 1, 8000.0),
        ],
        pricing=PricingInput(),
    )
