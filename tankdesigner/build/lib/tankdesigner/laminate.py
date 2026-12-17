"""Laminate and lamina calculations (EN 13121-3, Clause 7 and Annex B).

All unit strengths/moduli are expressed per kg/m^2 of glass as in the
standard: N/mm per kg/m^2 for unit strengths and unit moduli.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import standards
from .models import Layer, LaminateResult, LayerResult, ResinSystem


@dataclass
class _DirectionData:
    utus: float = 0.0
    unit_modulus: float = 0.0
    min_limiting_strain_pct: float = 0.0


# --------------------------------------------------------------------------
# Lamina thickness (7.4, Eq 1 / Annex B.2)
# --------------------------------------------------------------------------


def lamina_thickness_mm(
    glass_mass_kg_m2: float,
    glass_content_pct: float,
    resin_density_kg_m3: float,
    glass_density_kg_m3: float = standards.GLASS_DENSITY_KG_M3,
) -> float:
    """Thickness in mm of a layer containing ``glass_mass_kg_m2`` of glass.

    Derived from the layer masses and densities (7.4):
        t = 1000 * (1/rho_g + (100 - m_g)/(m_g * rho_r)) * glass_mass
    with m_g the glass content in percent and densities in kg/m^3.
    """
    if glass_content_pct <= 0:
        raise ValueError("glass content must be positive")
    per_kg = 1000.0 * (
        1.0 / glass_density_kg_m3
        + (100.0 - glass_content_pct) / (glass_content_pct * resin_density_kg_m3)
    )
    return per_kg * glass_mass_kg_m2


# --------------------------------------------------------------------------
# Table 3: unit strength and unit modulus of a lamina
# --------------------------------------------------------------------------


def _is_furane_or_phenolic(resin_kind: str) -> bool:
    return resin_kind in {"furane", "phenolic"}


def _csm_properties(resin_kind: str) -> tuple[float, float]:
    utus = (
        standards.CSM_UTUS_FURANE
        if _is_furane_or_phenolic(resin_kind)
        else standards.CSM_UTUS
    )
    return utus, standards.CSM_UNIT_MODULUS


def _wr_properties(
    warp_fraction: float, resin_kind: str, direction: str
) -> tuple[float, float]:
    """Table 3 values for woven roving.

    Warp is taken to be the hoop direction; ``direction`` selects which of
    warp/weft applies.  xi is the warp mass fraction.  For both warp and
    weft the formula applies while the relevant share is >= 1/6, below
    which the tabulated minimum applies.  Furane/phenolic warp uses the
    320 coefficient with a 40 minimum; the weft keeps the 500 coefficient.
    """
    xi = min(max(warp_fraction, 0.0), 1.0)
    furane = _is_furane_or_phenolic(resin_kind)
    if direction == "hoop":
        share = xi
        coefficient = 320.0 if furane else standards.WR_UTUS_COEF
    else:
        share = 1.0 - xi
        coefficient = standards.WR_UTUS_COEF
    minimum = 40.0 if furane else standards.WR_UTUS_MIN

    if share >= 1.0 / 6.0:
        utus = coefficient * share
        modulus = standards.WR_MODULUS_BASE + standards.WR_MODULUS_SLOPE * share
    else:
        utus = minimum
        modulus = standards.WR_MODULUS_BASE
    return utus, modulus


def _fw_properties(
    winding_angle_deg: float, resin_kind: str, direction: str
) -> tuple[float, float]:
    theta = math.radians(winding_angle_deg)
    utus = (
        standards.FW_UTUS_FURANE
        if _is_furane_or_phenolic(resin_kind)
        else standards.FW_UTUS
    )
    # Projection of the fibre direction: axial ~ cos^2, hoop ~ sin^2.
    weight = math.sin(theta) ** 2 if direction == "hoop" else math.cos(theta) ** 2
    return utus * weight, standards.FW_UNIT_MODULUS * weight


def lamina_properties(
    layer: Layer, resin_kind: str, direction: str
) -> tuple[float, float]:
    """Return (UTUS, unit modulus) of one layer for a load direction."""
    direction = direction.lower()
    if layer.reinforcement in {"CSM", "SM"}:
        # Surface mat is not listed in Table 3; it is a resin-rich veil, so
        # the CSM row is used for its (small) structural contribution.
        return _csm_properties(resin_kind)
    if layer.reinforcement == "WR":
        return _wr_properties(layer.warp_fraction, resin_kind, direction)
    if layer.reinforcement == "FW":
        return _fw_properties(layer.winding_angle_deg, resin_kind, direction)
    raise ValueError(f"unknown reinforcement '{layer.reinforcement}'")


# --------------------------------------------------------------------------
# Laminate build-up
# --------------------------------------------------------------------------


def _stack_positions(thicknesses: list[float]) -> list[float]:
    """Mid-plane distance of each layer for a stack in the given order."""
    total = sum(thicknesses)
    z = 0.0
    mids: list[float] = []
    for t in thicknesses:
        mids.append(z + t / 2.0 - total / 2.0)
        z += t
    return mids


def _resin_for(layer: Layer, resins: "ResinSystem | dict[str, ResinSystem]") -> ResinSystem:
    if isinstance(resins, ResinSystem):
        return resins
    return resins.get(layer.resin) or next(iter(resins.values()))


def build_laminate(
    name: str,
    layers: list[Layer],
    resins: "ResinSystem | dict[str, ResinSystem]",
    design_factor_k: float,
    resin_max_design_strain_pct: float,
    liner_max_design_strain_pct: float | None = None,
    glass_density_kg_m3: float = standards.GLASS_DENSITY_KG_M3,
) -> LaminateResult:
    """Build laminate properties in both directions (Annex B / Clause 8).

    ``resins`` is either one resin system for the whole laminate or a
    mapping of name to resin system, in which case each layer uses the
    resin named in ``layer.resin``.

    The design strain in each direction is the least of:
      * maximum lamina design strain for the resin (8.2.4 a),
      * allowable resin strain 0,1 * elongation at break (8.2.2),
      * laminate limiting strain U_lam / (K * X_lam) (8.2.3, Eq 8A),
      * minimum lamina limiting strain U_i / (K * X_i) (Eq 8B).
    """
    if not layers:
        raise ValueError(f"laminate '{name}' has no layers")

    layer_results: list[LayerResult] = []
    layer_resins: list[ResinSystem] = []
    direction_data = {"hoop": _DirectionData(), "axial": _DirectionData()}
    direction_data["hoop"].min_limiting_strain_pct = math.inf
    direction_data["axial"].min_limiting_strain_pct = math.inf

    thicknesses: list[float] = []
    glass_masses: list[float] = []
    for layer in layers:
        resin = _resin_for(layer, resins)
        layer_resins.append(resin)
        glass_mass = layer.mass_kg_m2 * layer.count
        thickness = lamina_thickness_mm(
            glass_mass, layer.glass_content_pct, resin.density_kg_m3, glass_density_kg_m3
        )
        resin_mass = glass_mass * (100.0 - layer.glass_content_pct) / layer.glass_content_pct
        thicknesses.append(thickness)
        glass_masses.append(glass_mass)

        per_dir: dict[str, tuple[float, float]] = {}
        for direction in ("hoop", "axial"):
            utus, modulus = lamina_properties(layer, resin.kind, direction)
            per_dir[direction] = (utus, modulus)
            data = direction_data[direction]
            data.utus += utus * glass_mass
            data.unit_modulus += modulus * glass_mass
            if modulus > 0:
                data.min_limiting_strain_pct = min(
                    data.min_limiting_strain_pct,
                    100.0 * utus / (design_factor_k * modulus),
                )

        utus_avg = (per_dir["hoop"][0] + per_dir["axial"][0]) / 2.0
        modulus_avg = (per_dir["hoop"][1] + per_dir["axial"][1]) / 2.0
        layer_results.append(
            LayerResult(
                reinforcement=layer.reinforcement,
                orientation=layer.orientation,
                mass_kg_m2=layer.mass_kg_m2,
                count=layer.count,
                glass_content_pct=layer.glass_content_pct,
                thickness_mm=thickness,
                utus=utus_avg,
                unit_modulus=modulus_avg,
                allowable_unit_load=0.0,  # filled in below
                glass_mass_kg_m2=glass_mass,
                resin_mass_kg_m2=resin_mass,
                resin=resin.name,
            )
        )

    total_thickness = sum(thicknesses)
    if total_thickness <= 0:
        raise ValueError(f"laminate '{name}' has zero thickness")

    # Design strain per direction.
    resin_strain = min(0.1 * resin.elongation_at_break_pct for resin in layer_resins)
    strains: dict[str, float] = {}
    for direction, data in direction_data.items():
        cap = resin_max_design_strain_pct
        if liner_max_design_strain_pct is not None:
            cap = min(cap, liner_max_design_strain_pct)
        laminate_limiting = (
            100.0 * data.utus / (design_factor_k * data.unit_modulus)
            if data.unit_modulus > 0
            else math.inf
        )
        strains[direction] = min(
            cap, resin_strain, laminate_limiting, data.min_limiting_strain_pct
        )

    # Allowable unit loads using the governing strain of each direction.
    # Strains are stored in percent, the design equations use the strain
    # as a fraction (0,23 % = 0,0023), hence the division by 100.
    for i, layer in enumerate(layers):
        glass_mass = glass_masses[i]
        allowable = 0.0
        for direction in ("hoop", "axial"):
            _, modulus = lamina_properties(layer, _resin_for(layer, resins).kind, direction)
            allowable += (strains[direction] / 100.0) * modulus * glass_mass
        layer_results[i].allowable_unit_load = allowable / 2.0

    glass_total = sum(glass_masses)
    resin_total = sum(x.resin_mass_kg_m2 for x in layer_results)

    # Flexural modulus (Annex B.4, Eq B.5/B.6).
    mids = _stack_positions(thicknesses)
    flex_terms = {"hoop": 0.0, "axial": 0.0}
    for i, layer in enumerate(layers):
        t = thicknesses[i]
        for direction in ("hoop", "axial"):
            _, modulus = lamina_properties(layer, _resin_for(layer, resins).kind, direction)
            x_i = modulus * glass_masses[i]  # E_i * t_i
            flex_terms[direction] += x_i * (t * t / 12.0 + mids[i] ** 2)
    flexural_modulus = {
        d: 12.0 * term / total_thickness**3 for d, term in flex_terms.items()
    }

    tensile_modulus = {
        d: data.unit_modulus / total_thickness for d, data in direction_data.items()
    }

    governing = min(strains.items(), key=lambda kv: kv[1])
    return LaminateResult(
        name=name,
        layers=layer_results,
        thickness_mm=total_thickness,
        glass_mass_kg_m2=glass_total,
        resin_mass_kg_m2=resin_total,
        utus=min(direction_data["hoop"].utus, direction_data["axial"].utus),
        unit_modulus=min(
            direction_data["hoop"].unit_modulus, direction_data["axial"].unit_modulus
        ),
        tensile_modulus_n_mm2=min(tensile_modulus.values()),
        flexural_modulus_n_mm2=min(flexural_modulus.values()),
        allowable_unit_load=min(
            strains[d] / 100.0 * direction_data[d].unit_modulus for d in strains
        ),
        design_strain_pct=governing[1],
        directions={
            d: {
                "utus": direction_data[d].utus,
                "unit_modulus": direction_data[d].unit_modulus,
                "allowable_unit_load": strains[d]
                / 100.0
                * direction_data[d].unit_modulus,
                "design_strain_pct": strains[d],
                "tensile_modulus_n_mm2": tensile_modulus[d],
                "flexural_modulus_n_mm2": flexural_modulus[d],
            }
            for d in ("hoop", "axial")
        },
    )


def major_reinforcement(layers: list[Layer]) -> str:
    """Dominant reinforcement family of a laminate, for the A5 table.

    Ties are resolved in favour of the more conservative family
    (CSM before WR before FW), matching the higher Table 5 values.
    """
    masses = {"CSM": 0.0, "WR": 0.0, "FW": 0.0, "SM": 0.0}
    for layer in layers:
        masses[layer.reinforcement] += layer.mass_kg_m2 * layer.count
    precedence = {"CSM": 3, "SM": 2, "WR": 1, "FW": 0}
    return max(masses.items(), key=lambda kv: (kv[1], precedence[kv[0]]))[0]


def fw_a5_row(layers: list[Layer]) -> str:
    """Choose the FW row of Table 5 depending on winding orientation."""
    hoop = axial = 0.0
    for layer in layers:
        if layer.reinforcement != "FW":
            continue
        theta = math.radians(layer.winding_angle_deg)
        mass = layer.mass_kg_m2 * layer.count
        hoop += mass * math.sin(theta) ** 2
        axial += mass * math.cos(theta) ** 2
    return "FW_hoop" if hoop >= axial else "FW_axial"
