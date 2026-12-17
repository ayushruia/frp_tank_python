"""Detailed cost build-up for a designed tank.

The engine takes the user's raw material prices and the laminate masses
produced by the design stage and returns a per-section breakdown plus a
rolled-up total suitable for a quotation.
"""

from __future__ import annotations

from .models import (
    Accessory,
    CostLine,
    PricingInput,
    PricingResult,
    SectionCost,
    SectionResult,
    TankSpec,
)


def _line(
    category: str,
    item: str,
    quantity: float,
    unit: str,
    unit_price: float,
) -> CostLine:
    return CostLine(
        category=category,
        item=item,
        quantity=quantity,
        unit=unit,
        unit_price=unit_price,
        amount=quantity * unit_price,
    )


# Reinforcements that are applied by hand and therefore attract the
# hand-moulding charge; filament winding (FW) does not.
HAND_LAYERED_REINFORCEMENTS = {"CSM", "WR", "SM"}


def glass_product_label(reinforcement: str, mass_kg_m2: float) -> str:
    """Human label of the glass product, e.g. 'CSM 450' or 'CR'."""
    if reinforcement == "FW":
        return "CR"
    if reinforcement == "SM":
        return "SM 30"
    return f"{reinforcement} {round(mass_kg_m2 * 1000)}"


def glass_unit_price(
    pricing: PricingInput, reinforcement: str, mass_kg_m2: float
) -> float:
    """Price per kg for a glass product (CR has a single fixed rate)."""
    grams = round(mass_kg_m2 * 1000)
    if reinforcement == "FW":
        return pricing.glass_price_cr_per_kg
    if reinforcement == "SM":
        return pricing.glass_price_sm_per_kg
    if reinforcement == "CSM":
        return {
            300: pricing.glass_price_csm300_per_kg,
            450: pricing.glass_price_csm450_per_kg,
            600: pricing.glass_price_csm600_per_kg,
        }.get(grams, pricing.glass_price_csm450_per_kg)
    return {
        610: pricing.glass_price_wr610_per_kg,
        810: pricing.glass_price_wr810_per_kg,
    }.get(grams, pricing.glass_price_wr610_per_kg)


def hand_layup_area_m2(section: SectionResult) -> float:
    """Moulded area of a section: section area times the number of hand
    moulding layers (counted as layer-equivalents, FW excluded)."""
    layer_count = sum(
        layer.count
        for layer in section.laminate.layers
        if layer.reinforcement in HAND_LAYERED_REINFORCEMENTS
    )
    return section.area_m2 * layer_count


def price_design(spec: TankSpec, sections: list[SectionResult]) -> PricingResult:
    pricing: PricingInput = spec.pricing
    section_costs: list[SectionCost] = []
    all_lines: list[CostLine] = []

    for section in sections:
        lam = section.laminate
        area = section.area_m2

        lines: list[CostLine] = []

        # Glass is priced per product (CSM 300/450/600, WR 610/810, CR).
        glass_by_product: dict[tuple[str, float], float] = {}
        for layer in lam.layers:
            key = (layer.reinforcement, round(layer.mass_kg_m2, 3))
            glass_by_product[key] = glass_by_product.get(key, 0.0) + layer.glass_mass_kg_m2
        for (reinforcement, mass), mass_per_m2 in glass_by_product.items():
            quantity = mass_per_m2 * area * (1.0 + pricing.glass_wastage_pct / 100.0)
            lines.append(
                _line(
                    "Glass reinforcement",
                    f"Glass – {glass_product_label(reinforcement, mass)}",
                    quantity,
                    "kg",
                    glass_unit_price(pricing, reinforcement, mass),
                )
            )

        # One resin line per resin system used in the section.
        resin_mass_by_system: dict[str, float] = {}
        for layer in lam.layers:
            resin_mass_by_system[layer.resin] = (
                resin_mass_by_system.get(layer.resin, 0.0) + layer.resin_mass_kg_m2
            )
        for resin_name, mass_per_m2 in resin_mass_by_system.items():
            quantity = mass_per_m2 * area * (1.0 + pricing.resin_wastage_pct / 100.0)
            resin_system = spec.resin_by_name(resin_name)
            lines.append(
                _line("Resin", f"Resin – {resin_system.name}", quantity, "kg",
                      resin_system.price_per_kg)
            )

        material_subtotal = sum(x.amount for x in lines)
        consumables = material_subtotal * pricing.consumables_pct / 100.0
        if consumables:
            lines.append(
                _line("Consumables", "Consumables", 1.0, "lot", consumables)
            )

        moulding_area = hand_layup_area_m2(section)
        if moulding_area > 0:
            lines.append(
                _line("Labour", "Hand moulding", moulding_area, "m2",
                      pricing.hand_moulding_rate_per_m2)
            )

        subtotal = sum(x.amount for x in lines)
        section_costs.append(SectionCost(section=section.name, lines=lines, subtotal=subtotal))
        all_lines.extend(lines)

    accessory_lines: list[CostLine] = []
    for accessory in spec.accessories:
        if accessory.name:
            accessory_lines.append(
                _line(
                    "Accessory",
                    accessory.name,
                    accessory.quantity,
                    "ea",
                    accessory.unit_price,
                )
            )

    material_total = sum(
        x.amount for x in all_lines if x.category not in {"Labour", "Consumables"}
    )
    labour_total = sum(x.amount for x in all_lines if x.category == "Labour")
    consumables = sum(x.amount for x in all_lines if x.category == "Consumables")
    accessories_total = sum(x.amount for x in accessory_lines)

    direct = material_total + labour_total + consumables
    overhead = direct * pricing.overhead_pct / 100.0
    margin = (direct + overhead) * pricing.margin_pct / 100.0
    packing = (direct + overhead + margin) * pricing.packing_pct / 100.0
    subtotal_before_tax = (
        direct + overhead + margin + packing + pricing.freight_flat + accessories_total
    )
    tax = subtotal_before_tax * pricing.tax_pct / 100.0

    return PricingResult(
        currency=pricing.currency,
        section_costs=section_costs,
        accessory_lines=accessory_lines,
        material_total=material_total,
        labour_total=labour_total,
        consumables=consumables,
        overhead=overhead,
        margin=margin,
        packing=packing,
        freight=pricing.freight_flat,
        accessories_total=accessories_total,
        subtotal_before_tax=subtotal_before_tax,
        tax=tax,
        grand_total=subtotal_before_tax + tax,
    )


def accessory_from_dict(data: dict[str, object]) -> Accessory:
    return Accessory.from_dict(data)


def pricing_from_dict(data: dict) -> PricingResult:
    """Rebuild a PricingResult from its JSON form (edited in the UI)."""

    def line(x: dict) -> CostLine:
        return CostLine(
            category=str(x.get("category", "")),
            item=str(x.get("item", "")),
            quantity=float(x.get("quantity", 0.0)),
            unit=str(x.get("unit", "")),
            unit_price=float(x.get("unit_price", 0.0)),
            amount=float(x.get("amount", 0.0)),
            hidden=bool(x.get("hidden", False)),
        )

    section_costs = [
        SectionCost(
            section=str(s.get("section", "")),
            lines=[line(x) for x in s.get("lines", [])],
            subtotal=float(s.get("subtotal", 0.0)),
        )
        for s in data.get("section_costs", [])
    ]
    return PricingResult(
        currency=str(data.get("currency", "INR")),
        section_costs=section_costs,
        accessory_lines=[line(x) for x in data.get("accessory_lines", [])],
        material_total=float(data.get("material_total", 0.0)),
        labour_total=float(data.get("labour_total", 0.0)),
        consumables=float(data.get("consumables", 0.0)),
        overhead=float(data.get("overhead", 0.0)),
        margin=float(data.get("margin", 0.0)),
        packing=float(data.get("packing", 0.0)),
        freight=float(data.get("freight", 0.0)),
        accessories_total=float(data.get("accessories_total", 0.0)),
        subtotal_before_tax=float(data.get("subtotal_before_tax", 0.0)),
        tax=float(data.get("tax", 0.0)),
        grand_total=float(data.get("grand_total", 0.0)),
    )
