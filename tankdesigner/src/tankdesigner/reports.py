"""HTML report generation from editable Jinja templates.

Templates live in ``tankdesigner/templates`` and can be overridden by
passing ``templates_dir`` or by setting the ``TANKDESIGNER_TEMPLATES``
environment variable, so vendors can customise documents without
touching the code.
"""

from __future__ import annotations

import os
from pathlib import Path

from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PackageLoader, select_autoescape

from .models import DesignResult

TEMPLATE_ENV_VAR = "TANKDESIGNER_TEMPLATES"

REPORT_TEMPLATES = {
    "design": "design_report.html.j2",
    "pricing": "pricing_report.html.j2",
    "quotation": "quotation.html.j2",
}


def _environment(templates_dir: str | Path | None = None) -> Environment:
    loaders = []
    override = templates_dir or os.environ.get(TEMPLATE_ENV_VAR)
    if override:
        loaders.append(FileSystemLoader(str(override)))
    loaders.append(PackageLoader("tankdesigner", "templates"))
    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=select_autoescape(["html", "j2", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["num"] = lambda value, digits=1: f"{value:,.{digits}f}"
    env.filters["money"] = lambda value: f"{value:,.2f}"
    env.filters["val"] = lambda value, digits=3: (
        "\u2013" if value is None else f"{value:,.{digits}f}"
    )
    return env


def _category_totals(pricing) -> dict[str, float]:
    totals: dict[str, float] = {}
    for section in pricing.section_costs:
        for line in section.lines:
            totals[line.category] = totals.get(line.category, 0.0) + line.amount
    for line in pricing.accessory_lines:
        totals[line.category] = totals.get(line.category, 0.0) + line.amount
    return totals


def _context(result: DesignResult) -> dict:
    spec = result.spec
    capacity = result.design.get("capacity", {})
    volume_l = float(capacity.get("total_l", 0.0))
    volume_m3 = float(capacity.get("total_m3", 0.0))
    section_checks = [c for c in result.checks if c.section != "Global"]
    global_checks = [c for c in result.checks if c.section == "Global"]
    passed = sum(1 for c in result.checks if c.passed)
    return {
        "r": result,
        "spec": spec,
        "project": spec.project,
        "design": result.design,
        "factors": result.design.get("factors", {}),
        "sections": result.sections,
        "checks": result.checks,
        "section_checks": section_checks,
        "global_checks": global_checks,
        "pricing": result.pricing,
        "category_totals": _category_totals(result.pricing) if result.pricing else {},
        "overall_pass": result.overall_pass,
        "assumptions": result.assumptions,
        "standard_edition": result.standard_edition,
        "check_count": len(result.checks),
        "check_passed": passed,
        "volume_m3": volume_m3,
        "volume_l": volume_l,
        "currency": spec.pricing.currency,
    }


def render(kind: str, result: DesignResult, templates_dir: str | Path | None = None) -> str:
    if kind not in REPORT_TEMPLATES:
        raise ValueError(f"unknown report kind '{kind}'")
    env = _environment(templates_dir)
    template = env.get_template(REPORT_TEMPLATES[kind])
    return template.render(**_context(result))


def render_design_report(result: DesignResult, templates_dir: str | Path | None = None) -> str:
    return render("design", result, templates_dir)


def render_pricing_report(result: DesignResult, templates_dir: str | Path | None = None) -> str:
    return render("pricing", result, templates_dir)


def render_quotation(result: DesignResult, templates_dir: str | Path | None = None) -> str:
    return render("quotation", result, templates_dir)
