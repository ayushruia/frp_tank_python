from pathlib import Path

import pytest

from tankdesigner.reports import (
    _environment,
    render_design_report,
    render_edited,
    render_pricing_report,
    render_quotation,
)
from tankdesigner.service import default_spec, run_design


@pytest.fixture(scope="module")
def result():
    return run_design(default_spec())


def test_design_report_contains_sections_and_checks(result):
    html = render_design_report(result)
    assert "GRP Tank Design &amp; Validation Report" in html
    assert "SHELL-HOOP" in html
    assert "KNUCKLE-AXL" in html
    assert "Layer sequence" in html
    assert "GLOBAL-HDT" in html
    assert result.standard_edition in html


def test_design_report_shows_eligibility(result):
    html = render_design_report(result)
    assert ("ELIGIBLE" in html) is result.overall_pass


def test_pricing_report_contains_totals(result):
    html = render_pricing_report(result)
    assert "GRP Tank Pricing Report" in html
    formatted = f"{result.pricing.grand_total:,.2f}"
    assert formatted in html
    assert "Grand total" in html
    assert "Accessories" in html


def test_quotation_is_abridged(result):
    html = render_quotation(result)
    assert "QUOTATION" in html
    assert "Price summary" in html
    assert "Terms and conditions" in html
    formatted = f"{result.pricing.grand_total:,.2f}"
    assert formatted in html


def test_custom_template_override(result, tmp_path):
    override = Path(tmp_path)
    (override / "design_report.html.j2").write_text(
        "CUSTOM TEMPLATE {{ project.name }}", encoding="utf-8"
    )
    html = render_design_report(result, templates_dir=override)
    assert html.startswith("CUSTOM TEMPLATE")
    assert result.spec.project.name in html


def test_env_var_template_override(result, tmp_path, monkeypatch):
    override = Path(tmp_path)
    (override / "quotation.html.j2").write_text("ENV {{ currency }}", encoding="utf-8")
    monkeypatch.setenv("TANKDESIGNER_TEMPLATES", str(override))
    html = render_quotation(result)
    assert html.startswith("ENV ")
    assert result.spec.pricing.currency in html


def test_environment_has_expected_filters():
    env = _environment()
    assert env.filters["money"](1234.5) == "1,234.50"
    assert env.filters["val"](None) == "\u2013"


def test_render_edited_pricing_uses_edited_values(result):
    data = result.to_dict()
    pricing = data["pricing"]
    pricing["grand_total"] = 999999.99
    pricing["section_costs"][0]["lines"][0]["amount"] = 123456.78
    html = render_edited("pricing", data, pricing)
    assert "999,999.99" in html
    assert "123,456.78" in html


def test_render_edited_quotation_fields(result):
    data = result.to_dict()
    quotation = {
        "reference": "Q-42",
        "date": "2026-12-17",
        "customer": "ACME Tanks",
        "attention": "Mr. Smith",
        "order_value": 424242.42,
        "terms": ["Custom term one", "Custom term two"],
        "notes": "Special note",
    }
    html = render_edited("quotation", data, data["pricing"], quotation)
    assert "Q-42" in html
    assert "ACME Tanks" in html
    assert "Mr. Smith" in html
    assert "424,242.42" in html
    assert "Custom term one" in html and "Custom term two" in html
    assert "Special note" in html


def test_render_edited_rejects_unknown_kind(result):
    with pytest.raises(ValueError):
        render_edited("design", result.to_dict(), result.to_dict()["pricing"])


def test_quotation_quantity_multiplies_the_summary(result):
    data = result.to_dict()
    pricing = data["pricing"]
    fabrication = sum(s["subtotal"] for s in pricing["section_costs"]) + pricing["overhead"] + pricing["margin"]
    html = render_edited(
        "quotation", data, pricing, {"quantity": 2, "order_value": None}
    )
    assert f"{fabrication * 2:,.2f}" in html
    assert f"{pricing['grand_total'] * 2:,.2f}" in html
    assert "2 tanks" in html


def test_hidden_pricing_lines_are_priced_but_not_shown(result):
    data = result.to_dict()
    pricing = data["pricing"]
    line = pricing["section_costs"][0]["lines"][0]
    line["hidden"] = True
    line["item"] = "Unique hidden item"
    grand = pricing["grand_total"]
    html = render_edited("pricing", data, pricing)
    assert "Unique hidden item" not in html
    assert f"{grand:,.2f}" in html


def test_quotation_hides_overhead_and_margin(result):
    html = render_quotation(result)
    assert "Overhead and margin" not in html
    pricing = result.pricing
    fabrication = sum(s.subtotal for s in pricing.section_costs)
    fabrication += pricing.overhead + pricing.margin
    assert f"{fabrication:,.2f}" in html


def test_hidden_summary_rows_are_not_in_the_pricing_report(result):
    data = result.to_dict()
    pricing = data["pricing"]
    pricing["summary_hidden"] = ["overhead", "margin"]
    html = render_edited("pricing", data, pricing)
    assert "Overhead" not in html
    assert "Margin" not in html
    assert "Grand total" in html


def test_design_report_shows_total_tank_weight(result):
    html = render_design_report(result)
    assert "Total tank weight (empty)" in html
    assert f"{result.design['weight']['total_kg']:,.1f}" in html
    assert "Weight (empty) kg" in html


def test_pricing_report_shows_total_tank_weight(result):
    html = render_pricing_report(result)
    assert "Total tank weight (empty)" in html
    assert f"{result.design['weight']['total_kg']:,.1f}" in html
