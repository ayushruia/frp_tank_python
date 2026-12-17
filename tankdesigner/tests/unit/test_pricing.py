import pytest

from tankdesigner.service import default_spec, run_design


@pytest.fixture(scope="module")
def priced():
    spec = default_spec()
    return spec, run_design(spec, include_gad=False)


def test_totals_are_consistent(priced):
    _, result = priced
    pricing = result.pricing
    assert pricing.grand_total == pytest.approx(pricing.subtotal_before_tax + pricing.tax)
    assert pricing.subtotal_before_tax == pytest.approx(
        pricing.material_total
        + pricing.labour_total
        + pricing.consumables
        + pricing.overhead
        + pricing.margin
        + pricing.packing
        + pricing.freight
        + pricing.accessories_total
    )


def test_accessories_are_priced(priced):
    spec, result = priced
    assert result.pricing.accessories_total == pytest.approx(
        sum(a.quantity * a.unit_price for a in spec.accessories)
    )
    assert len(result.pricing.accessory_lines) == len(spec.accessories)


def test_every_section_has_a_cost_block(priced):
    _, result = priced
    assert [c.section for c in result.pricing.section_costs] == [
        s.name for s in result.sections
    ]
    for section_cost in result.pricing.section_costs:
        assert section_cost.subtotal == pytest.approx(
            sum(line.amount for line in section_cost.lines)
        )


def test_higher_resin_price_increases_total(priced):
    spec, result = priced
    cheap = spec.resins[0].price_per_kg
    spec.resins[0].price_per_kg = cheap * 2
    try:
        expensive_result = run_design(spec, include_gad=False)
        assert expensive_result.pricing.grand_total > result.pricing.grand_total
    finally:
        spec.resins[0].price_per_kg = cheap


def test_material_wastage_applied():
    spec = default_spec()
    result = run_design(spec, include_gad=False)
    shell_cost = next(
        c for c in result.pricing.section_costs if c.section == "Shell"
    )
    glass_lines = [l for l in shell_cost.lines if l.category == "Glass reinforcement"]
    shell = next(s for s in result.sections if s.name == "Shell")
    expected = (
        shell.laminate.glass_mass_kg_m2
        * shell.area_m2
        * (1 + spec.pricing.glass_wastage_pct / 100)
    )
    assert sum(l.quantity for l in glass_lines) == pytest.approx(expected)


def test_glass_prices_differ_by_reinforcement_type():
    spec = default_spec()
    spec.pricing.glass_price_csm450_per_kg = 100.0
    spec.pricing.glass_price_wr610_per_kg = 300.0
    result = run_design(spec, include_gad=False)
    shell_cost = next(c for c in result.pricing.section_costs if c.section == "Shell")
    csm = next(l for l in shell_cost.lines if l.item == "Glass – CSM 450")
    wr = next(l for l in shell_cost.lines if l.item == "Glass – WR 610")
    assert csm.unit_price == pytest.approx(100.0)
    assert wr.unit_price == pytest.approx(300.0)


def test_glass_unit_price_per_product():
    from tankdesigner.models import PricingInput
    from tankdesigner.pricing import glass_unit_price

    p = PricingInput(
        glass_price_csm300_per_kg=1.0,
        glass_price_csm450_per_kg=2.0,
        glass_price_csm600_per_kg=3.0,
        glass_price_wr610_per_kg=4.0,
        glass_price_wr810_per_kg=5.0,
        glass_price_cr_per_kg=6.0,
    )
    assert glass_unit_price(p, "CSM", 0.3) == 1.0
    assert glass_unit_price(p, "CSM", 0.45) == 2.0
    assert glass_unit_price(p, "CSM", 0.6) == 3.0
    assert glass_unit_price(p, "WR", 0.61) == 4.0
    assert glass_unit_price(p, "WR", 0.81) == 5.0
    assert glass_unit_price(p, "FW", 0.5) == 6.0
    assert glass_unit_price(p, "FW", 1.0) == 6.0


def test_tax_and_currency(priced):
    spec, result = priced
    assert result.pricing.currency == spec.pricing.currency
    assert result.pricing.tax == pytest.approx(
        result.pricing.subtotal_before_tax * spec.pricing.tax_pct / 100
    )


def test_hand_moulding_charge_applies_to_hand_layers():
    spec = default_spec()
    result = run_design(spec, include_gad=False)
    shell = next(s for s in result.sections if s.name == "Shell")
    cost = next(c for c in result.pricing.section_costs if c.section == "Shell")
    line = next(l for l in cost.lines if l.item == "Hand moulding")
    hand_layers = sum(
        l.count for l in shell.laminate.layers if l.reinforcement in {"CSM", "WR", "SM"}
    )
    assert line.quantity == pytest.approx(shell.area_m2 * hand_layers)
    assert line.unit == "m2"
    assert line.unit_price == pytest.approx(spec.pricing.hand_moulding_rate_per_m2)


def test_filament_winding_has_no_moulding_charge():
    from tankdesigner.models import Layer

    spec = default_spec()
    spec.sections["shell"] = [Layer("FW", 0.6, count=3, winding_angle_deg=90)]
    result = run_design(spec, include_gad=False)
    cost = next(c for c in result.pricing.section_costs if c.section == "Shell")
    assert not any(l.category == "Labour" for l in cost.lines)


def test_moulding_rate_is_configurable():
    spec = default_spec()
    base = run_design(spec, include_gad=False).pricing.labour_total
    spec.pricing.hand_moulding_rate_per_m2 *= 2
    doubled = run_design(spec, include_gad=False).pricing.labour_total
    assert doubled == pytest.approx(2 * base)


def test_each_resin_system_has_its_own_price():
    from tankdesigner.models import ResinSystem

    spec = default_spec()
    spec.resins.append(
        ResinSystem(
            name="Furane barrier",
            kind="furane",
            density_kg_m3=1250.0,
            hdt_c=90.0,
            elongation_at_break_pct=1.5,
            price_per_kg=800.0,
        )
    )
    spec.sections["shell"][0].resin = "Furane barrier"
    result = run_design(spec, include_gad=False)
    shell_cost = next(c for c in result.pricing.section_costs if c.section == "Shell")
    furane = next(l for l in shell_cost.lines if "Furane" in l.item)
    polyester = next(l for l in shell_cost.lines if "Isophthalic" in l.item)
    assert furane.unit_price == pytest.approx(800.0)
    assert polyester.unit_price == pytest.approx(spec.resins[0].price_per_kg)
