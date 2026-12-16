from pathlib import Path

import pytest

from tankdesigner.reports import (
    _environment,
    render_design_report,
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
