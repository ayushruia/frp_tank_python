"""Domain models for the tank designer.

Two families of dataclasses live here:

* input models (``ProjectInfo`` ... ``TankSpec``) parsed from JSON, and
* result models (``LayerResult`` ... ``DesignResult``) produced by the
  calculation engine and serialised back to JSON for the CLI/API.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


def _get(data: dict[str, Any], key: str, default: Any) -> Any:
    value = data.get(key)
    return default if value is None else value


def _pressure_mpa(
    data: dict[str, Any], name: str, default: float | None
) -> float | None:
    """Read a pressure in MPa, accepting legacy bar fields (1 bar = 0,1 MPa)."""
    value = data.get(f"{name}_mpa")
    if value is None and data.get(f"{name}_bar") is not None:
        value = float(data[f"{name}_bar"]) * 0.1
    return default if value is None else float(value)


# --------------------------------------------------------------------------
# Input models
# --------------------------------------------------------------------------


@dataclass
class ProjectInfo:
    name: str = "GRP Tank Project"
    customer: str = ""
    vendor: str = ""
    location: str = ""
    document_no: str = ""
    revision: str = "0"
    date: str = ""
    prepared_by: str = ""
    checked_by: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "ProjectInfo":
        d = d or {}
        return cls(**{f: str(_get(d, f, getattr(cls, f))) for f in cls.__dataclass_fields__})


@dataclass
class ResinSystem:
    name: str = "UP general purpose"
    kind: str = "polyester"  # polyester | vinylester | furane | phenolic | epoxy
    density_kg_m3: float = 1200.0
    hdt_c: float = 70.0
    elongation_at_break_pct: float = 2.5
    price_per_kg: float = 250.0

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "ResinSystem":
        d = d or {}
        return cls(
            name=str(_get(d, "name", cls.name)),
            kind=str(_get(d, "kind", cls.kind)).lower(),
            density_kg_m3=float(_get(d, "density_kg_m3", cls.density_kg_m3)),
            hdt_c=float(_get(d, "hdt_c", cls.hdt_c)),
            elongation_at_break_pct=float(
                _get(d, "elongation_at_break_pct", cls.elongation_at_break_pct)
            ),
            price_per_kg=float(_get(d, "price_per_kg", cls.price_per_kg)),
        )


@dataclass
class Layer:
    """One lamina layer.

    ``mass_kg_m2`` is the glass mass per square metre of a single layer
    (0.45 = 450 g/m^2 CSM).  ``count`` layers of the same type are stacked.
    ``orientation`` is one of ``isotropic`` (CSM), ``hoop``, ``axial`` or
    ``wound`` (filament winding at ``winding_angle`` degrees to the axis).
    For woven roving ``warp_fraction`` is the fraction of glass mass in the
    warp direction (Table 3 uses the symbol xi).
    """

    reinforcement: str = "CSM"  # CSM | WR | FW
    mass_kg_m2: float = 0.45
    count: int = 1
    glass_content_pct: float = 30.0
    orientation: str = "isotropic"
    winding_angle_deg: float = 90.0
    warp_fraction: float = 0.5
    resin: str = ""  # name of the resin system from TankSpec.resins

    def __post_init__(self) -> None:
        self.reinforcement = self.reinforcement.upper()

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Layer":
        return cls(
            reinforcement=str(_get(d, "reinforcement", "CSM")),
            mass_kg_m2=float(_get(d, "mass_kg_m2", 0.45)),
            count=int(_get(d, "count", 1)),
            glass_content_pct=float(_get(d, "glass_content_pct", 30.0)),
            orientation=str(_get(d, "orientation", "isotropic")),
            winding_angle_deg=float(_get(d, "winding_angle_deg", 90.0)),
            warp_fraction=float(_get(d, "warp_fraction", 0.5)),
            resin=str(_get(d, "resin", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "reinforcement": self.reinforcement,
            "mass_kg_m2": self.mass_kg_m2,
            "count": self.count,
            "glass_content_pct": self.glass_content_pct,
            "orientation": self.orientation,
            "winding_angle_deg": self.winding_angle_deg,
            "warp_fraction": self.warp_fraction,
            "resin": self.resin,
        }


@dataclass
class Accessory:
    name: str = ""
    quantity: float = 1.0
    unit_price: float = 0.0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Accessory":
        return cls(
            name=str(_get(d, "name", "")),
            quantity=float(_get(d, "quantity", 1.0)),
            unit_price=float(_get(d, "unit_price", 0.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
        }


@dataclass
class PricingInput:
    """User-supplied economics.  All prices are per kilogram unless stated."""

    currency: str = "INR"
    glass_price_csm300_per_kg: float = 170.0
    glass_price_csm450_per_kg: float = 180.0
    glass_price_csm600_per_kg: float = 190.0
    glass_price_wr610_per_kg: float = 210.0
    glass_price_wr810_per_kg: float = 230.0
    glass_price_cr_per_kg: float = 260.0
    glass_price_sm_per_kg: float = 250.0
    resin_wastage_pct: float = 5.0
    glass_wastage_pct: float = 5.0
    hand_moulding_rate_per_m2: float = 150.0
    consumables_pct: float = 3.0
    overhead_pct: float = 10.0
    margin_pct: float = 20.0
    packing_pct: float = 1.0
    freight_flat: float = 0.0
    tax_pct: float = 18.0

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "PricingInput":
        d = d or {}
        kwargs: dict[str, Any] = {}
        for name, f in cls.__dataclass_fields__.items():
            default = getattr(cls, name)
            value = _get(d, name, default)
            kwargs[name] = str(value) if name == "currency" else float(value)
        return cls(**kwargs)

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in self.__dataclass_fields__}


@dataclass
class ExtraSection:
    """An additional (or optional) section of the design.

    ``kind`` is ``custom`` (free-form geometry) or ``stiffener_ring``
    (a ring stiffener on the shell, which also reduces the buckling
    length between stiffeners).
    """

    name: str = "Extra section"
    kind: str = "custom"  # custom | stiffener_ring
    layers: list[Layer] = field(default_factory=list)
    count: int = 1
    ring_width_mm: float = 100.0
    ring_tip_width_mm: float = 60.0
    ring_depth_mm: float = 20.0
    ring_position: str = "intermediate"  # intermediate | top_edge
    area_m2: float | None = None
    volume_l: float | None = None
    holds_liquid: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ExtraSection":
        return cls(
            name=str(_get(d, "name", "Extra section")),
            kind=str(_get(d, "kind", "custom")),
            layers=[Layer.from_dict(x) for x in (d.get("layers") or [])],
            count=int(_get(d, "count", 1)),
            ring_width_mm=float(_get(d, "ring_width_mm", 100.0)),
            ring_tip_width_mm=float(_get(d, "ring_tip_width_mm", 60.0)),
            ring_depth_mm=float(_get(d, "ring_depth_mm", 20.0)),
            ring_position=str(_get(d, "ring_position", "intermediate")),
            area_m2=None if d.get("area_m2") is None else float(d["area_m2"]),
            volume_l=None if d.get("volume_l") is None else float(d["volume_l"]),
            holds_liquid=bool(_get(d, "holds_liquid", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "layers": [x.to_dict() for x in self.layers],
            "count": self.count,
            "ring_width_mm": self.ring_width_mm,
            "ring_tip_width_mm": self.ring_tip_width_mm,
            "ring_depth_mm": self.ring_depth_mm,
            "ring_position": self.ring_position,
            "area_m2": self.area_m2,
            "volume_l": self.volume_l,
            "holds_liquid": self.holds_liquid,
        }


@dataclass
class ShellCourse:
    """One cylindrical shell course: its height and laminate."""

    height_mm: float = 1000.0
    layers: list[Layer] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ShellCourse":
        return cls(
            height_mm=float(_get(d, "height_mm", 1000.0)),
            layers=[Layer.from_dict(x) for x in (d.get("layers") or [])],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "height_mm": self.height_mm,
            "layers": [x.to_dict() for x in self.layers],
        }


@dataclass
class TankSpec:
    project: ProjectInfo = field(default_factory=ProjectInfo)
    tank_type: str = "vertical"  # vertical | horizontal | rectangular
    diameter_mm: float = 2000.0
    width_mm: float = 1000.0  # rectangular tanks only
    shell_height_mm: float = 3000.0
    bottom_type: str = "flat_supported"  # flat_supported | flat_self_supporting | dished | conical
    top_type: str = "flat_cover"  # flat_cover | open | cone
    top_edge_type: str = "type1"  # type1 (built-in) | type2 (simply supported)
    cone_slope_deg: float = 15.0  # cone top slope from horizontal
    bottom_cone_slope_deg: float = 15.0  # conical bottom slope from horizontal
    knuckle_radius_mm: float = 25.0
    design_pressure_mpa: float = 0.0
    vacuum_pressure_mpa: float = 0.0
    liquid_density_kg_m3: float = 1000.0
    desired_capacity_l: float | None = None
    design_temperature_c: float = 40.0
    insulated: bool = False
    chemical_factor_a2: float = 1.15
    design_method: str = "basic"  # basic | advanced
    a1_basis: str = "sample_laminates_basic"
    a5_source: str = "table"  # table | test
    a5_tension: float | None = None
    a5_flexural: float | None = None
    design_life_years: float = 10.0
    resins: list[ResinSystem] = field(default_factory=lambda: [ResinSystem()])
    sections: dict[str, list[Layer]] = field(default_factory=dict)
    shell_courses: list[ShellCourse] = field(default_factory=list)
    extra_sections: list[ExtraSection] = field(default_factory=list)
    thermoplastic_liner: str | None = None  # e.g. "PVC-U"
    wind_pressure_kn_m2: float = 0.0
    snow_load_kn_m2: float = 0.0
    top_walkable: bool = False
    test_pressure_mpa: float | None = None
    saddle_angle_deg: float = 120.0
    saddle_width_mm: float = 200.0
    saddle_distance_mm: float | None = None
    horizontal_support: str = "saddles"  # saddles | full
    end1_type: str = "flat"  # flat | torispherical | hemispherical | ellipsoidal
    end2_type: str = "flat"
    underground: bool = False
    burial_depth_mm: float = 2130.0  # UL 1316 minimum burial depth
    groundwater_depth_mm: float | None = None  # from grade, None = flooding at grade
    soil_density_kg_m3: float = 1800.0
    wheel_load_kn: float = 71.2  # HS-20 highway wheel load
    anchor_capacity_kn: float = 0.0
    accessories: list[Accessory] = field(default_factory=list)
    pricing: PricingInput = field(default_factory=PricingInput)

    # -- helpers -------------------------------------------------------
    def __post_init__(self) -> None:
        self.normalize()

    def normalize(self) -> None:
        """Resolve missing resin references on the section layers.

        Called after construction and again before validation, because
        callers may replace ``sections`` entries later.
        """
        if not self.resins:
            self.resins = [ResinSystem()]
        names = {r.name for r in self.resins}
        all_layer_lists = list(self.sections.values()) + [
            extra.layers for extra in self.extra_sections
        ] + [course.layers for course in self.shell_courses]
        for extra in self.extra_sections:
            if extra.kind == "stiffener_ring" and extra.ring_position == "top_edge":
                # there is only one stiffener at the top edge
                extra.count = 1
        for layers in all_layer_lists:
            for layer in layers:
                if not layer.resin or layer.resin not in names:
                    layer.resin = self.resins[0].name

    @property
    def resin(self) -> ResinSystem:
        """First resin system (convenience / backward compatibility)."""
        return self.resins[0]

    def resin_by_name(self, name: str) -> ResinSystem:
        for resin in self.resins:
            if resin.name == name:
                return resin
        return self.resins[0]

    def used_resins(self) -> list[ResinSystem]:
        """Resin systems referenced by at least one layer, in order."""
        used: list[ResinSystem] = []
        layer_lists = list(self.sections.values()) + [
            extra.layers for extra in self.extra_sections
        ] + [course.layers for course in self.shell_courses]
        for layers in layer_lists:
            for layer in layers:
                resin = self.resin_by_name(layer.resin)
                if resin not in used:
                    used.append(resin)
        return used or list(self.resins)

    @property
    def liquid_level(self) -> float:
        """Design liquid level derived from the desired capacity, capped at H."""
        if self.desired_capacity_l is None:
            return self.shell_height_mm
        area_mm2 = math.pi * self.radius_mm**2
        if area_mm2 <= 0:
            return 0.0
        return min(self.desired_capacity_l * 1e6 / area_mm2, self.shell_height_mm)

    @property
    def radius_mm(self) -> float:
        return self.diameter_mm / 2.0

    def section_layers(self, name: str) -> list[Layer]:
        return list(self.sections.get(name, []))

    def end_layers(self, index: int) -> list[Layer]:
        """Laminate of end 1/2, falling back to the legacy top laminate."""
        layers = self.sections.get(f"end{index}")
        if layers:
            return list(layers)
        fallback = self.sections.get("top") or self.sections.get("shell")
        return list(fallback or [])

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.tank_type not in {"vertical", "horizontal", "rectangular"}:
            errors.append("tank_type must be 'vertical', 'horizontal' or 'rectangular'")
        if self.diameter_mm <= 0:
            errors.append("diameter_mm must be positive")
        if self.tank_type == "rectangular" and self.width_mm <= 0:
            errors.append("width_mm must be positive for a rectangular tank")
        if self.tank_type == "horizontal" and self.saddle_width_mm <= 0:
            errors.append("saddle_width_mm must be positive")
        if self.horizontal_support not in {"saddles", "full"}:
            errors.append("horizontal_support must be 'saddles' or 'full'")
        if self.underground:
            if self.burial_depth_mm < 0:
                errors.append("burial_depth_mm must be >= 0")
            if self.soil_density_kg_m3 <= 0:
                errors.append("soil_density_kg_m3 must be positive")
            if self.wheel_load_kn < 0:
                errors.append("wheel_load_kn must be >= 0")
            if self.anchor_capacity_kn < 0:
                errors.append("anchor_capacity_kn must be >= 0")
        if self.shell_height_mm <= 0:
            errors.append("shell_height_mm must be positive")
        if self.design_pressure_mpa < 0:
            errors.append("design_pressure_mpa must be >= 0")
        if self.vacuum_pressure_mpa < 0:
            errors.append("vacuum_pressure_mpa must be >= 0")
        if self.liquid_density_kg_m3 <= 0:
            errors.append("liquid_density_kg_m3 must be positive")
        if self.desired_capacity_l is not None and self.desired_capacity_l < 0:
            errors.append("desired_capacity_l must be >= 0")
        if not (0 < self.chemical_factor_a2):
            errors.append("chemical_factor_a2 must be positive")
        if self.design_method not in {"basic", "advanced"}:
            errors.append("design_method must be 'basic' or 'advanced'")
        if self.a1_basis not in {
            "historical_test_data_18m",
            "historical_test_data_12m",
            "sample_laminates_basic",
            "vessel_cutouts_basic",
            "sample_laminates_advanced",
            "vessel_cutouts_advanced",
            "historic_with_verification",
        }:
            errors.append(f"unknown a1_basis '{self.a1_basis}'")
        if not self.section_layers("shell"):
            errors.append("sections.shell must contain at least one layer")
        if self.tank_type != "horizontal" and not self.section_layers("bottom"):
            errors.append("sections.bottom must contain at least one layer")
        if self.tank_type != "horizontal" and self.top_type == "flat_cover" and not self.section_layers("top"):
            errors.append("sections.top is required for a flat cover top")
        if self.tank_type == "horizontal":
            for index, end_type in ((1, self.end1_type), (2, self.end2_type)):
                if end_type not in {"flat", "torispherical", "hemispherical", "ellipsoidal"}:
                    errors.append(
                        f"end{index}_type must be 'flat', 'torispherical', "
                        "'hemispherical' or 'ellipsoidal'"
                    )
                if end_type != "flat" and not self.end_layers(index):
                    errors.append(f"sections.end{index} is required for a {end_type} end")
        if self.top_type not in {"open", "flat_cover", "cone"}:
            errors.append("top_type must be 'open', 'flat_cover' or 'cone'")
        if self.bottom_type not in {
            "flat_supported",
            "flat_self_supporting",
            "dished",
            "conical",
        }:
            errors.append(
                "bottom_type must be 'flat_supported', 'flat_self_supporting', "
                "'dished' or 'conical'"
            )
        if self.bottom_type == "conical" and not (0.0 < self.bottom_cone_slope_deg < 60.0):
            errors.append("bottom_cone_slope_deg must be between 0 and 60 degrees")
        if self.top_type == "cone":
            if not self.section_layers("top"):
                errors.append("sections.top is required for a cone top")
            if not (0.0 < self.cone_slope_deg < 60.0):
                errors.append("cone_slope_deg must be between 0 and 60 degrees")
        if not self.resins:
            errors.append("at least one resin system is required")
        resin_names = {r.name for r in self.resins}
        for resin in self.resins:
            if resin.hdt_c <= 40:
                errors.append(
                    f"resin '{resin.name}': hdt_c must be greater than 40 C for the A3 factor"
                )
        for name, layers in self.sections.items():
            if not layers:
                errors.append(f"sections.{name} is empty")
            for layer in layers:
                if layer.mass_kg_m2 <= 0:
                    errors.append(f"sections.{name}: layer mass must be positive")
                if not (0 < layer.glass_content_pct < 100):
                    errors.append(f"sections.{name}: glass content must be between 0 and 100 %")
                if layer.resin not in resin_names:
                    errors.append(
                        f"sections.{name}: unknown resin system '{layer.resin}'"
                    )
        for index, course in enumerate(self.shell_courses, start=1):
            label = f"shell_courses[{index}]"
            if course.height_mm <= 0:
                errors.append(f"{label}: height_mm must be positive")
            if not course.layers:
                errors.append(f"{label}: at least one layer is required")
            for layer in course.layers:
                if layer.mass_kg_m2 <= 0:
                    errors.append(f"{label}: layer mass must be positive")
                if not (0 < layer.glass_content_pct < 100):
                    errors.append(f"{label}: glass content must be between 0 and 100 %")
                if layer.resin not in resin_names:
                    errors.append(f"{label}: unknown resin system '{layer.resin}'")
        if self.shell_courses:
            total = sum(course.height_mm for course in self.shell_courses)
            if abs(total - self.shell_height_mm) > 1.0:
                errors.append(
                    f"shell_courses heights sum to {total:g} mm but "
                    f"shell_height_mm is {self.shell_height_mm:g} mm"
                )
        for index, extra in enumerate(self.extra_sections, start=1):
            label = f"extra_sections[{index}]"
            if extra.kind not in {"custom", "stiffener_ring"}:
                errors.append(f"{label}: unknown kind '{extra.kind}'")
            if extra.count < 1:
                errors.append(f"{label}: count must be at least 1")
            if not extra.layers:
                errors.append(f"{label}: at least one layer is required")
            if extra.kind == "stiffener_ring" and extra.ring_width_mm <= 0:
                errors.append(f"{label}: ring_width_mm must be positive")
            for layer in extra.layers:
                if layer.mass_kg_m2 <= 0:
                    errors.append(f"{label}: layer mass must be positive")
                if not (0 < layer.glass_content_pct < 100):
                    errors.append(f"{label}: glass content must be between 0 and 100 %")
                if layer.resin not in resin_names:
                    errors.append(f"{label}: unknown resin system '{layer.resin}'")
        return errors

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TankSpec":
        sections_raw = d.get("sections") or {}
        sections = {
            str(name): [Layer.from_dict(x) for x in layers]
            for name, layers in sections_raw.items()
        }
        if d.get("resins") is not None:
            resins = [ResinSystem.from_dict(x) for x in d["resins"]]
        elif d.get("resin") is not None:
            resins = [ResinSystem.from_dict(d["resin"])]
        else:
            resins = [ResinSystem()]
        desired_capacity = d.get("desired_capacity_l")
        if desired_capacity is None and d.get("liquid_level_mm") is not None:
            # backward compatibility with the old liquid-level field
            radius = float(_get(d, "diameter_mm", 2000.0)) / 2.0
            desired_capacity = math.pi * radius**2 * float(d["liquid_level_mm"]) / 1e6
        return cls(
            project=ProjectInfo.from_dict(d.get("project")),
            tank_type=str(_get(d, "tank_type", "vertical")),
            diameter_mm=float(_get(d, "diameter_mm", 2000.0)),
            width_mm=float(_get(d, "width_mm", 1000.0)),
            shell_height_mm=float(_get(d, "shell_height_mm", 3000.0)),
            bottom_type=str(_get(d, "bottom_type", "flat_supported")),
            top_type=str(_get(d, "top_type", "flat_cover")),
            top_edge_type=str(_get(d, "top_edge_type", "type1")),
            cone_slope_deg=float(_get(d, "cone_slope_deg", 15.0)),
            bottom_cone_slope_deg=float(_get(d, "bottom_cone_slope_deg", 15.0)),
            knuckle_radius_mm=float(_get(d, "knuckle_radius_mm", 25.0)),
            design_pressure_mpa=_pressure_mpa(d, "design_pressure", 0.0),
            vacuum_pressure_mpa=_pressure_mpa(d, "vacuum_pressure", 0.0),
            liquid_density_kg_m3=float(_get(d, "liquid_density_kg_m3", 1000.0)),
            desired_capacity_l=(
                None if desired_capacity is None else float(desired_capacity)
            ),
            design_temperature_c=float(_get(d, "design_temperature_c", 40.0)),
            insulated=bool(_get(d, "insulated", False)),
            chemical_factor_a2=float(_get(d, "chemical_factor_a2", 1.15)),
            design_method=str(_get(d, "design_method", "basic")),
            a1_basis=str(_get(d, "a1_basis", "sample_laminates_basic")),
            a5_source=str(_get(d, "a5_source", "table")),
            a5_tension=(None if d.get("a5_tension") is None else float(d["a5_tension"])),
            a5_flexural=(None if d.get("a5_flexural") is None else float(d["a5_flexural"])),
            design_life_years=float(_get(d, "design_life_years", 10.0)),
            resins=resins,
            sections=sections,
            shell_courses=[
                ShellCourse.from_dict(x) for x in (d.get("shell_courses") or [])
            ],
            extra_sections=[
                ExtraSection.from_dict(x) for x in (d.get("extra_sections") or [])
            ],
            thermoplastic_liner=d.get("thermoplastic_liner"),
            wind_pressure_kn_m2=float(_get(d, "wind_pressure_kn_m2", 0.0)),
            snow_load_kn_m2=float(_get(d, "snow_load_kn_m2", 0.0)),
            top_walkable=bool(_get(d, "top_walkable", False)),
            test_pressure_mpa=_pressure_mpa(d, "test_pressure", None),
            saddle_angle_deg=float(_get(d, "saddle_angle_deg", 120.0)),
            saddle_width_mm=float(_get(d, "saddle_width_mm", 200.0)),
            saddle_distance_mm=(
                None if d.get("saddle_distance_mm") is None else float(d["saddle_distance_mm"])
            ),
            horizontal_support=str(_get(d, "horizontal_support", "saddles")),
            end1_type=str(_get(d, "end1_type", "flat")),
            end2_type=str(_get(d, "end2_type", "flat")),
            underground=bool(_get(d, "underground", False)),
            burial_depth_mm=float(_get(d, "burial_depth_mm", 2130.0)),
            groundwater_depth_mm=(
                None if d.get("groundwater_depth_mm") is None else float(d["groundwater_depth_mm"])
            ),
            soil_density_kg_m3=float(_get(d, "soil_density_kg_m3", 1800.0)),
            wheel_load_kn=float(_get(d, "wheel_load_kn", 71.2)),
            anchor_capacity_kn=float(_get(d, "anchor_capacity_kn", 0.0)),
            accessories=[Accessory.from_dict(x) for x in (d.get("accessories") or [])],
            pricing=PricingInput.from_dict(d.get("pricing")),
        )

    def to_dict(self) -> dict[str, Any]:
        self.normalize()  # emit a canonical spec (resin references resolved)
        return {
            "project": {f: getattr(self.project, f) for f in self.project.__dataclass_fields__},
            "tank_type": self.tank_type,
            "diameter_mm": self.diameter_mm,
            "width_mm": self.width_mm,
            "shell_height_mm": self.shell_height_mm,
            "bottom_type": self.bottom_type,
            "top_type": self.top_type,
            "top_edge_type": self.top_edge_type,
            "cone_slope_deg": self.cone_slope_deg,
            "bottom_cone_slope_deg": self.bottom_cone_slope_deg,
            "knuckle_radius_mm": self.knuckle_radius_mm,
            "design_pressure_mpa": self.design_pressure_mpa,
            "vacuum_pressure_mpa": self.vacuum_pressure_mpa,
            "liquid_density_kg_m3": self.liquid_density_kg_m3,
            "desired_capacity_l": self.desired_capacity_l,
            "design_temperature_c": self.design_temperature_c,
            "insulated": self.insulated,
            "chemical_factor_a2": self.chemical_factor_a2,
            "design_method": self.design_method,
            "a1_basis": self.a1_basis,
            "a5_source": self.a5_source,
            "a5_tension": self.a5_tension,
            "a5_flexural": self.a5_flexural,
            "design_life_years": self.design_life_years,
            "resins": [
                {f: getattr(resin, f) for f in resin.__dataclass_fields__}
                for resin in self.resins
            ],
            "sections": {k: [x.to_dict() for x in v] for k, v in self.sections.items()},
            "shell_courses": [x.to_dict() for x in self.shell_courses],
            "extra_sections": [x.to_dict() for x in self.extra_sections],
            "thermoplastic_liner": self.thermoplastic_liner,
            "wind_pressure_kn_m2": self.wind_pressure_kn_m2,
            "snow_load_kn_m2": self.snow_load_kn_m2,
            "top_walkable": self.top_walkable,
            "test_pressure_mpa": self.test_pressure_mpa,
            "saddle_angle_deg": self.saddle_angle_deg,
            "saddle_width_mm": self.saddle_width_mm,
            "saddle_distance_mm": self.saddle_distance_mm,
            "horizontal_support": self.horizontal_support,
            "end1_type": self.end1_type,
            "end2_type": self.end2_type,
            "underground": self.underground,
            "burial_depth_mm": self.burial_depth_mm,
            "groundwater_depth_mm": self.groundwater_depth_mm,
            "soil_density_kg_m3": self.soil_density_kg_m3,
            "wheel_load_kn": self.wheel_load_kn,
            "anchor_capacity_kn": self.anchor_capacity_kn,
            "accessories": [x.to_dict() for x in self.accessories],
            "pricing": self.pricing.to_dict(),
        }


# --------------------------------------------------------------------------
# Result models
# --------------------------------------------------------------------------


@dataclass
class LayerResult:
    reinforcement: str
    orientation: str
    mass_kg_m2: float
    count: int
    glass_content_pct: float
    thickness_mm: float
    utus: float
    unit_modulus: float
    allowable_unit_load: float
    glass_mass_kg_m2: float
    resin_mass_kg_m2: float
    resin: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in self.__dataclass_fields__}


@dataclass
class LaminateResult:
    name: str
    layers: list[LayerResult]
    thickness_mm: float
    glass_mass_kg_m2: float
    resin_mass_kg_m2: float
    utus: float
    unit_modulus: float
    tensile_modulus_n_mm2: float
    flexural_modulus_n_mm2: float
    allowable_unit_load: float
    design_strain_pct: float
    directions: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "layers": [x.to_dict() for x in self.layers],
            "thickness_mm": self.thickness_mm,
            "glass_mass_kg_m2": self.glass_mass_kg_m2,
            "resin_mass_kg_m2": self.resin_mass_kg_m2,
            "utus": self.utus,
            "unit_modulus": self.unit_modulus,
            "tensile_modulus_n_mm2": self.tensile_modulus_n_mm2,
            "flexural_modulus_n_mm2": self.flexural_modulus_n_mm2,
            "allowable_unit_load": self.allowable_unit_load,
            "design_strain_pct": self.design_strain_pct,
            "directions": self.directions,
        }


@dataclass
class CheckResult:
    check_id: str
    title: str
    clause: str
    passed: bool
    required: float | None = None
    actual: float | None = None
    unit: str = ""
    margin: float | None = None  # actual/required - 1 for ">=" checks
    details: str = ""
    section: str = ""
    equation: str = ""
    criterion: str = "≥"  # "≥" actual must reach required, "≤" actual must not exceed required
    advisory: bool = False  # reported but does not affect overall eligibility

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in self.__dataclass_fields__}


@dataclass
class SectionResult:
    name: str
    kind: str
    area_m2: float
    laminate: LaminateResult
    applied_unit_load: float
    checks: list[CheckResult] = field(default_factory=list)
    volume_l: float = 0.0
    capacity_volume_l: float = 0.0
    max_capacity_volume_l: float = 0.0
    holds_liquid: bool = False
    parameters: dict[str, Any] = field(default_factory=dict)
    # Dry (empty) structural mass of the section, filled in by
    # populate_section_masses(): laminate kg/m² × developed area.
    mass_kg: float = 0.0
    glass_mass_kg: float = 0.0
    resin_mass_kg: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "area_m2": self.area_m2,
            "volume_l": self.volume_l,
            "capacity_volume_l": self.capacity_volume_l,
            "max_capacity_volume_l": self.max_capacity_volume_l,
            "holds_liquid": self.holds_liquid,
            "parameters": self.parameters,
            "mass_kg": self.mass_kg,
            "glass_mass_kg": self.glass_mass_kg,
            "resin_mass_kg": self.resin_mass_kg,
            "laminate": self.laminate.to_dict(),
            "applied_unit_load": self.applied_unit_load,
            "checks": [c.to_dict() for c in self.checks],
        }


def section_developed_area_m2(section: SectionResult) -> float:
    """Area of laminate that must be moulded for a section.

    For plate sections this is the section area.  A stiffener ring's
    ``area_m2`` is its footprint on the shell, while the laminate follows
    the trapezoidal webs and tip; its developed area is the ring material
    volume divided by the laminate thickness.
    """
    if section.kind == "stiffener_ring" and section.laminate.thickness_mm > 0:
        return section.volume_l / section.laminate.thickness_mm
    return section.area_m2


def populate_section_masses(sections: list[SectionResult]) -> None:
    """Fill in each section's dry glass/resin/total mass (kg)."""
    for section in sections:
        area = section_developed_area_m2(section)
        section.glass_mass_kg = section.laminate.glass_mass_kg_m2 * area
        section.resin_mass_kg = section.laminate.resin_mass_kg_m2 * area
        section.mass_kg = section.glass_mass_kg + section.resin_mass_kg


def weight_summary(
    sections: list[SectionResult], liquid_mass_kg: float = 0.0, g: float = 9.81
) -> dict[str, Any]:
    """Total empty-tank weight block for the design output.

    ``liquid_mass_kg`` is reported separately: the tank weight itself
    never includes the contents.
    """
    total = sum(s.mass_kg for s in sections)
    return {
        "total_kg": total,
        "total_n": total * g,
        "glass_kg": sum(s.glass_mass_kg for s in sections),
        "resin_kg": sum(s.resin_mass_kg for s in sections),
        "liquid_kg": liquid_mass_kg,
        "sections": [
            {
                "section": s.name,
                "mass_kg": s.mass_kg,
                "glass_kg": s.glass_mass_kg,
                "resin_kg": s.resin_mass_kg,
            }
            for s in sections
        ],
    }


@dataclass
class CostLine:
    category: str
    item: str
    quantity: float
    unit: str
    unit_price: float
    amount: float
    hidden: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in self.__dataclass_fields__}


@dataclass
class SectionCost:
    section: str
    lines: list[CostLine]
    subtotal: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "lines": [x.to_dict() for x in self.lines],
            "subtotal": self.subtotal,
        }


@dataclass
class PricingResult:
    currency: str
    section_costs: list[SectionCost]
    accessory_lines: list[CostLine]
    material_total: float
    labour_total: float
    consumables: float
    overhead: float
    margin: float
    packing: float
    freight: float
    accessories_total: float
    subtotal_before_tax: float
    tax: float
    grand_total: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "currency": self.currency,
            "section_costs": [x.to_dict() for x in self.section_costs],
            "accessory_lines": [x.to_dict() for x in self.accessory_lines],
            "material_total": self.material_total,
            "labour_total": self.labour_total,
            "consumables": self.consumables,
            "overhead": self.overhead,
            "margin": self.margin,
            "packing": self.packing,
            "freight": self.freight,
            "accessories_total": self.accessories_total,
            "subtotal_before_tax": self.subtotal_before_tax,
            "tax": self.tax,
            "grand_total": self.grand_total,
        }


@dataclass
class DesignResult:
    spec: TankSpec
    standard_edition: str
    design: dict[str, Any]
    sections: list[SectionResult]
    checks: list[CheckResult]
    overall_pass: bool
    assumptions: list[str]
    pricing: PricingResult | None = None
    gad_svg: str | None = None

    def to_dict(self, include_svg: bool = False) -> dict[str, Any]:
        d: dict[str, Any] = {
            "standard_edition": self.standard_edition,
            "project": {
                f: getattr(self.spec.project, f)
                for f in self.spec.project.__dataclass_fields__
            },
            "input": self.spec.to_dict(),
            "design": self.design,
            "sections": [s.to_dict() for s in self.sections],
            "checks": [c.to_dict() for c in self.checks],
            "overall_pass": self.overall_pass,
            "assumptions": self.assumptions,
            "pricing": self.pricing.to_dict() if self.pricing else None,
        }
        if include_svg:
            d["gad_svg"] = self.gad_svg
        return d
