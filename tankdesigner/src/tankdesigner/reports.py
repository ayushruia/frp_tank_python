"""HTML report generation from editable Jinja templates.

Templates live in ``tankdesigner/templates`` and can be overridden by
passing ``templates_dir`` or by setting the ``TANKDESIGNER_TEMPLATES``
environment variable, so vendors can customise documents without
touching the code.
"""

from __future__ import annotations

import os
from pathlib import Path

from jinja2 import (
    ChoiceLoader,
    Environment,
    FileSystemLoader,
    PackageLoader,
    Undefined,
    select_autoescape,
)

from . import STANDARD_EDITION
from .models import DesignResult, ProjectInfo, TankSpec
from .pricing import pricing_from_dict

TEMPLATE_ENV_VAR = "TANKDESIGNER_TEMPLATES"

DEFAULT_QUOTATION_TERMS = [
    "Prices are in the quotation currency, ex-works, exclusive of duties other than those shown above.",
    "Quotation validity: 30 days from the date of issue.",
    "Payment terms: 50 % with order, balance before dispatch – to be agreed at order stage.",
    "Delivery: to be agreed at order stage; lead time starts on receipt of a technically clarified order.",
    "The tank is designed for the process conditions supplied by the customer. Any change to pressure, temperature, liquid density or connections will require a revised design and quotation.",
    "Design documentation (design & validation report, pricing report and GAD) will be delivered with the order.",
]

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
    env.filters["num"] = lambda value, digits=1: (
        "\u2013"
        if value is None or isinstance(value, Undefined)
        else f"{value:,.{digits}f}"
    )
    env.filters["money"] = lambda value: (
        "\u2013"
        if value is None or isinstance(value, Undefined)
        else f"{value:,.2f}"
    )
    env.filters["val"] = lambda value, digits=3: (
        "\u2013"
        if value is None or isinstance(value, Undefined)
        else f"{value:,.{digits}f}"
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
    max_capacity_l = float(capacity.get("max_l", volume_l))
    weight = result.design.get("weight") or {}
    total_weight_kg = float(
        weight.get("total_kg", sum(s.mass_kg for s in result.sections))
    )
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
        "max_capacity_l": max_capacity_l,
        "total_weight_kg": total_weight_kg,
        "weight": weight,
        "currency": spec.pricing.currency,
        "quotation": {"terms": DEFAULT_QUOTATION_TERMS},
        "summary_hidden": [],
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


def render_edited(
    kind: str,
    result_dict: dict,
    pricing_dict: dict,
    quotation: dict | None = None,
    templates_dir: str | Path | None = None,
) -> str:
    """Render a pricing/quotation document from edited UI data.

    ``result_dict`` is the JSON of a previous design run (used for the
    project header, geometry and specification summary), ``pricing_dict``
    is the edited pricing structure and ``quotation`` the edited quotation
    fields.
    """
    if kind not in {"pricing", "quotation"}:
        raise ValueError(f"edited rendering is not available for '{kind}'")
    env = _environment(templates_dir)
    project = ProjectInfo.from_dict(result_dict.get("project"))
    spec = TankSpec.from_dict(result_dict.get("input") or {})
    pricing = pricing_from_dict(pricing_dict)
    design = result_dict.get("design") or {}
    capacity = design.get("capacity", {})
    quotation_data = dict(quotation or {})
    quotation_data.setdefault("terms", DEFAULT_QUOTATION_TERMS)

    context = {
        "r": None,
        "spec": spec,
        "project": project,
        "design": design,
        "factors": design.get("factors", {}),
        "sections": result_dict.get("sections") or [],
        "checks": [],
        "section_checks": [],
        "global_checks": [],
        "pricing": pricing,
        "category_totals": _category_totals(pricing),
        "overall_pass": bool(result_dict.get("overall_pass")),
        "assumptions": [],
        "standard_edition": STANDARD_EDITION,
        "check_count": 0,
        "check_passed": 0,
        "volume_l": float(capacity.get("total_l", 0.0)),
        "volume_m3": float(capacity.get("total_m3", 0.0)),
        "max_capacity_l": float(
            capacity.get("max_l", capacity.get("total_l", 0.0))
        ),
        "total_weight_kg": float(
            (design.get("weight") or {}).get(
                "total_kg",
                sum(
                    float(s.get("mass_kg", 0.0))
                    for s in (result_dict.get("sections") or [])
                ),
            )
        ),
        "weight": design.get("weight") or {},
        "currency": pricing.currency,
        "quotation": quotation_data,
        "summary_hidden": pricing_dict.get("summary_hidden") or [],
    }
    return env.get_template(REPORT_TEMPLATES[kind]).render(**context)
