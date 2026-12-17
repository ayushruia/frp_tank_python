"""2D general arrangement drawing (GAD) as an SVG.

Side elevation plus plan view of a vertical cylindrical tank, with
dimensions and section call-outs.  The SVG is self-contained so it can
be downloaded from the CLI or the web UI.
"""

from __future__ import annotations

import math

from xml.sax.saxutils import escape

from .models import SectionResult, TankSpec


def _text(x: float, y: float, value: str, size: int = 12, anchor: str = "start", weight: str = "normal") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(value)}</text>'
    )


def _dimension_h(x1: float, x2: float, y: float, label: str) -> str:
    return (
        f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
        f'stroke="#333" marker-start="url(#arrow)" marker-end="url(#arrow)"/>'
        + _text((x1 + x2) / 2, y - 6, label, 11, "middle")
    )


def _dimension_v(y1: float, y2: float, x: float, label: str) -> str:
    return (
        f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" '
        f'stroke="#333" marker-start="url(#arrow)" marker-end="url(#arrow)"/>'
        + f'<text x="{x + 6:.1f}" y="{(y1 + y2) / 2:.1f}" font-size="11" '
        f'text-anchor="start">{escape(label)}</text>'
    )


def render_gad(spec: TankSpec, sections: list[SectionResult]) -> str:
    if spec.tank_type == "horizontal":
        return _render_horizontal(spec)
    if spec.tank_type == "rectangular":
        return _render_rectangular(spec)
    return _render_vertical(spec, sections)


def _render_horizontal(spec: TankSpec) -> str:
    D = spec.diameter_mm
    L = spec.shell_height_mm
    A = spec.saddle_distance_mm if spec.saddle_distance_mm is not None else L / 4.0
    scale = min(430.0 / L, 170.0 / D)
    w, h = L * scale, D * scale
    x0, y0 = 110.0, 190.0
    y1 = y0 + h
    half_saddle = max(14.0, min(40.0, spec.saddle_width_mm * scale / 2.0))

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="680" viewBox="0 0 900 680" font-family="Helvetica, Arial, sans-serif">',
        "<defs>"
        '<marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">'
        '<path d="M0,1 L6,4 L0,7 z" fill="#333"/></marker>'
        '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse">'
        '<path d="M0,6 L6,0" stroke="#888" stroke-width="0.7"/></pattern>'
        "</defs>",
        '<rect x="0" y="0" width="900" height="680" fill="#ffffff"/>',
        _text(x0 + w / 2, 110, "SIDE ELEVATION", 13, "middle", "bold"),
    ]
    parts.append(
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#f4f7fb" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    # flat ends
    for x in (x0, x0 + w):
        parts.append(
            f'<line x1="{x:.1f}" y1="{y0:.1f}" x2="{x:.1f}" y2="{y1:.1f}" stroke="#1f3b5c" stroke-width="2.2"/>'
        )
    # liquid level
    fill = spec.desired_capacity_l or 0.0
    radius = D / 2.0
    level = radius
    if fill > 0:
        import math as _math

        lo, hi = 0.0, 2 * radius
        target = fill * 1e6
        for _ in range(60):
            mid = (lo + hi) / 2
            area = (
                radius**2 * _math.acos((radius - mid) / radius)
                - (radius - mid) * _math.sqrt(max(2 * radius * mid - mid**2, 0))
            )
            if area * L < target:
                lo = mid
            else:
                hi = mid
        level = (lo + hi) / 2
    liquid_y = y1 - level * scale
    parts.append(
        f'<line x1="{x0 + 2:.1f}" y1="{liquid_y:.1f}" x2="{x0 + w - 2:.1f}" y2="{liquid_y:.1f}" stroke="#2b7bb9" stroke-width="1" stroke-dasharray="6 4"/>'
    )
    parts.append(_text(x0 + w + 6, liquid_y + 4, "LL", 10))
    # supports
    if spec.horizontal_support == "full":
        parts.append(
            f'<rect x="{x0 - 14:.1f}" y="{y1:.1f}" width="{w + 28:.1f}" height="18" '
            f'fill="url(#hatch)" stroke="#1f3b5c" stroke-width="1.2"/>'
        )
        parts.append(_text(x0 + w / 2, y1 + 34, "FULLY SUPPORTED", 10, "middle"))
    else:
        for saddle_x in (x0 + A * scale, x0 + w - A * scale):
            parts.append(
                f'<polygon points="{saddle_x - half_saddle:.1f},{y1:.1f} {saddle_x + half_saddle:.1f},{y1:.1f} '
                f'{saddle_x + half_saddle + 12:.1f},{y1 + 38:.1f} {saddle_x - half_saddle - 12:.1f},{y1 + 38:.1f}" '
                f'fill="#e2e9f2" stroke="#1f3b5c" stroke-width="1.2"/>'
            )
    parts.append(
        f'<line x1="{x0 - 50:.1f}" y1="{y1 + 38:.1f}" x2="{x0 + w + 50:.1f}" y2="{y1 + 38:.1f}" stroke="#555" stroke-width="1.2"/>'
    )
    parts.append(_dimension_h(x0, x0 + w, y1 + 75, f"L = {L:g} mm"))
    parts.append(_dimension_v(y0, y1, x0 + w + 55, f"Ø{D:g} mm"))
    if spec.horizontal_support != "full":
        parts.append(_dimension_h(x0, x0 + A * scale, y1 + 45, f"A = {A:g} mm"))

    # end view
    pcx, pcy, prad = 640.0, 260.0, min(110.0, h / 2)
    parts.append(_text(pcx, 130, "END VIEW", 13, "middle", "bold"))
    parts.append(
        f'<circle cx="{pcx:.1f}" cy="{pcy:.1f}" r="{prad:.1f}" fill="#f4f7fb" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    parts.append(
        f'<line x1="{pcx - prad:.1f}" y1="{pcy:.1f}" x2="{pcx + prad:.1f}" y2="{pcy:.1f}" stroke="#333" marker-start="url(#arrow)" marker-end="url(#arrow)"/>'
    )
    parts.append(_text(pcx, pcy - 8, f"Ø{D:g} mm", 11, "middle"))
    parts.append(_title_block(spec, "GENERAL ARRANGEMENT – HORIZONTAL TANK"))
    parts.append("</svg>")
    return "\n".join(parts)


def _render_rectangular(spec: TankSpec) -> str:
    L = spec.diameter_mm
    W = spec.width_mm
    H = spec.shell_height_mm
    scale = min(300.0 / L, 210.0 / H, 200.0 / W)
    w, h = L * scale, H * scale
    x0, y0 = 120.0, 200.0
    y1 = y0 + h

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="680" viewBox="0 0 900 680" font-family="Helvetica, Arial, sans-serif">',
        "<defs>"
        '<marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">'
        '<path d="M0,1 L6,4 L0,7 z" fill="#333"/></marker>'
        "</defs>",
        '<rect x="0" y="0" width="900" height="680" fill="#ffffff"/>',
        _text(x0 + w / 2, 150, "FRONT ELEVATION", 13, "middle", "bold"),
    ]
    parts.append(
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#f4f7fb" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    fill = spec.desired_capacity_l or 0.0
    fill_height = min(fill * 1e6 / (L * W), H) if fill else H
    liquid_y = y1 - fill_height * scale
    parts.append(
        f'<line x1="{x0 + 2:.1f}" y1="{liquid_y:.1f}" x2="{x0 + w - 2:.1f}" y2="{liquid_y:.1f}" stroke="#2b7bb9" stroke-width="1" stroke-dasharray="6 4"/>'
    )
    parts.append(_text(x0 + w + 6, liquid_y + 4, "LL", 10))
    parts.append(_dimension_h(x0, x0 + w, y1 + 60, f"L = {L:g} mm"))
    parts.append(_dimension_v(y0, y1, x0 + w + 40, f"H = {H:g} mm"))

    # plan view
    px0, py0 = 560.0, 230.0
    pw, ph = L * scale, W * scale
    parts.append(_text(px0 + pw / 2, 200, "PLAN", 13, "middle", "bold"))
    parts.append(
        f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#f4f7fb" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    parts.append(_dimension_h(px0, px0 + pw, py0 + ph + 45, f"L = {L:g} mm"))
    parts.append(_dimension_v(py0, py0 + ph, px0 + pw + 40, f"W = {W:g} mm"))
    parts.append(_title_block(spec, "GENERAL ARRANGEMENT – RECTANGULAR TANK"))
    parts.append("</svg>")
    return "\n".join(parts)


def _title_block(spec: TankSpec, label: str) -> str:
    tb_x, tb_y, tb_w, tb_h = 40.0, 560.0, 820.0, 95.0
    project = spec.project
    return "\n".join(
        [
            f'<rect x="{tb_x}" y="{tb_y}" width="{tb_w}" height="{tb_h}" fill="#ffffff" stroke="#1f3b5c" stroke-width="1.2"/>',
            f'<line x1="{tb_x}" y1="{tb_y + 30}" x2="{tb_x + tb_w}" y2="{tb_y + 30}" stroke="#1f3b5c"/>',
            f'<line x1="{tb_x}" y1="{tb_y + 62}" x2="{tb_x + tb_w}" y2="{tb_y + 62}" stroke="#1f3b5c"/>',
            f'<line x1="{tb_x + 450}" y1="{tb_y}" x2="{tb_x + 450}" y2="{tb_y + tb_h}" stroke="#1f3b5c"/>',
            _text(tb_x + 10, tb_y + 20, project.name, 12, weight="bold"),
            _text(tb_x + 10, tb_y + 50, f"Document: {project.document_no or '-'}", 10),
            _text(tb_x + 10, tb_y + 82, label, 11, weight="bold"),
            _text(tb_x + 460, tb_y + 20, f"Customer: {project.customer or '-'}", 10),
            _text(tb_x + 460, tb_y + 50, f"Rev: {project.revision}    Date: {project.date or '-'}", 10),
            _text(tb_x + 460, tb_y + 82, "Designed to EN 13121-3:2008+A1:2010", 10),
        ]
    )


def _render_vertical(spec: TankSpec, sections: list[SectionResult]) -> str:
    D = spec.diameter_mm
    H = spec.shell_height_mm

    # Drawing area for the elevation.
    max_w, max_h = 260.0, 330.0
    scale = min(max_w / D, max_h / H)
    w = D * scale
    h = H * scale

    cx = 260.0
    top = 140.0
    bottom = top + h
    left = cx - w / 2
    right = cx + w / 2

    thickness_by_name = {s.name: s.laminate.thickness_mm for s in sections}
    t_shell = thickness_by_name.get("Shell", 0.0)
    t_bottom = thickness_by_name.get("Bottom", 0.0)
    t_top = thickness_by_name.get("Top cover", 0.0)

    parts: list[str] = []
    parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="680" '
        'viewBox="0 0 900 680" font-family="Helvetica, Arial, sans-serif">'
    )
    parts.append(
        "<defs>"
        '<marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">'
        '<path d="M0,1 L6,4 L0,7 z" fill="#333"/></marker>'
        '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse">'
        '<path d="M0,6 L6,0" stroke="#888" stroke-width="0.7"/></pattern>'
        "</defs>"
    )
    parts.append(f'<rect x="0" y="0" width="900" height="680" fill="#ffffff"/>')

    # ---- side elevation -------------------------------------------------
    parts.append(_text(cx, 100, "SIDE ELEVATION", 13, "middle", "bold"))

    # Shell with a light fill and hatched wall.
    parts.append(
        f'<rect x="{left:.1f}" y="{top:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'fill="#f4f7fb" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    # Wall hatch strips (exaggerated for legibility).
    wall = max(3.0, min(6.0, w * 0.012))
    parts.append(
        f'<rect x="{left:.1f}" y="{top:.1f}" width="{wall:.1f}" height="{h:.1f}" '
        f'fill="url(#hatch)" stroke="none"/>'
    )
    parts.append(
        f'<rect x="{right - wall:.1f}" y="{top:.1f}" width="{wall:.1f}" height="{h:.1f}" '
        f'fill="url(#hatch)" stroke="none"/>'
    )

    # Bottom with knuckle fillets.
    knuckle = min(14.0, w * 0.08)
    parts.append(
        f'<path d="M {left:.1f} {bottom:.1f} Q {left:.1f} {bottom + knuckle:.1f} '
        f'{left + knuckle:.1f} {bottom + knuckle:.1f} L {right - knuckle:.1f} '
        f'{bottom + knuckle:.1f} Q {right:.1f} {bottom + knuckle:.1f} {right:.1f} '
        f'{bottom:.1f}" fill="none" stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    parts.append(
        f'<line x1="{left + knuckle:.1f}" y1="{bottom + knuckle:.1f}" '
        f'x2="{right - knuckle:.1f}" y2="{bottom + knuckle:.1f}" '
        f'stroke="#1f3b5c" stroke-width="1.6"/>'
    )

    # Top: cover, cone or open rim.
    cone_height_px = 0.0
    if spec.top_type == "flat_cover":
        parts.append(
            f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{right:.1f}" y2="{top:.1f}" '
            f'stroke="#1f3b5c" stroke-width="2.2"/>'
        )
    elif spec.top_type == "cone":
        cone_height_px = (w / 2.0) * math.tan(math.radians(spec.cone_slope_deg))
        parts.append(
            f'<path d="M {left:.1f} {top:.1f} L {cx:.1f} {top - cone_height_px:.1f} '
            f'L {right:.1f} {top:.1f}" fill="none" stroke="#1f3b5c" stroke-width="1.8"/>'
        )
    else:
        parts.append(
            f'<path d="M {left:.1f} {top:.1f} Q {cx:.1f} {top - 26:.1f} {right:.1f} '
            f'{top:.1f}" fill="none" stroke="#1f3b5c" stroke-width="1.4" '
            f'stroke-dasharray="5 3"/>'
        )

    # Stiffener rings (extra sections of kind stiffener_ring).
    rings = [x for x in spec.extra_sections if x.kind == "stiffener_ring"]
    intermediate_rings = sum(x.count for x in rings if x.ring_position == "intermediate")
    top_edge_rings = sum(x.count for x in rings if x.ring_position == "top_edge")
    for i in range(intermediate_rings):
        y = bottom - h * (i + 1) / (intermediate_rings + 1)
        parts.append(
            f'<line x1="{left:.1f}" y1="{y:.1f}" x2="{right:.1f}" y2="{y:.1f}" '
            f'stroke="#1f3b5c" stroke-width="3"/>'
        )
    if top_edge_rings:
        parts.append(
            f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{right:.1f}" y2="{top:.1f}" '
            f'stroke="#1f3b5c" stroke-width="4"/>'
        )
    ring_parts = []
    if intermediate_rings:
        ring_parts.append(f"{intermediate_rings} intermediate")
    if top_edge_rings:
        ring_parts.append(f"{top_edge_rings} top edge")
    if ring_parts:
        parts.append(
            _text(right + 8, bottom - h / 2, "RINGS: " + ", ".join(ring_parts), 9)
        )

    # Liquid level.
    liquid_y = bottom - (spec.liquid_level / H) * h if H else bottom
    parts.append(
        f'<line x1="{left + 2:.1f}" y1="{liquid_y:.1f}" x2="{right - 2:.1f}" '
        f'y2="{liquid_y:.1f}" stroke="#2b7bb9" stroke-width="1" stroke-dasharray="6 4"/>'
    )
    parts.append(_text(right + 8, liquid_y + 4, "LL", 10))
    parts.append(
        f'<rect x="{left + 2:.1f}" y="{liquid_y:.1f}" width="{w - 4:.1f}" '
        f'height="{bottom + knuckle - liquid_y:.1f}" fill="#2b7bb9" opacity="0.08"/>'
    )

    # Ground line.
    parts.append(
        f'<line x1="{left - 60:.1f}" y1="{bottom + knuckle:.1f}" x2="{right + 60:.1f}" '
        f'y2="{bottom + knuckle:.1f}" stroke="#555" stroke-width="1.2"/>'
    )

    # Call-outs.
    callouts = [
        ("SHELL", left + w * 0.35, top + h * 0.30, left - 80, top + h * 0.22),
        ("BOTTOM", cx, bottom + knuckle, cx - 110, bottom + knuckle + 45),
        (f"KNUCKLE r={spec.knuckle_radius_mm:g}", left, bottom, left - 80, bottom + 45),
    ]
    if spec.top_type == "flat_cover":
        callouts.append(("TOP COVER", right, top, right + 40, top - 18))
    elif spec.top_type == "cone":
        callouts.append(
            (
                f"CONE TOP {spec.cone_slope_deg:g}°",
                cx,
                top - cone_height_px,
                cx,
                top - 60,
            )
        )
    for label, x1, y1, x2, y2 in callouts:
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#666" stroke-width="0.8"/>'
        )
        anchor = "start" if x2 >= x1 else "end"
        parts.append(_text(x2, y2 - 4, label, 10, anchor))

    # Dimensions.
    parts.append(_dimension_h(left, right, bottom + knuckle + 70, f"Ø{D:g} mm"))
    parts.append(_dimension_v(top, bottom, right + 46, f"H = {H:g} mm"))
    overall_mm = (bottom + knuckle - (top - cone_height_px)) / scale
    parts.append(
        _dimension_v(top - cone_height_px, bottom + knuckle, right + 96, f"{overall_mm:,.0f} mm overall")
    )

    # Thickness notes.
    notes = [f"Shell t = {t_shell:.1f} mm"]
    if t_bottom:
        notes.append(f"Bottom t = {t_bottom:.1f} mm")
    if t_top:
        notes.append(f"Top t = {t_top:.1f} mm")
    for i, note in enumerate(notes):
        parts.append(_text(left - 80, top + h + 110 + i * 16, note, 10))

    # ---- plan view ------------------------------------------------------
    pcx, pcy, prad = 650.0, 280.0, min(110.0, w / 2)
    parts.append(_text(pcx, 130, "PLAN VIEW", 13, "middle", "bold"))
    parts.append(
        f'<circle cx="{pcx:.1f}" cy="{pcy:.1f}" r="{prad:.1f}" fill="#f4f7fb" '
        f'stroke="#1f3b5c" stroke-width="1.6"/>'
    )
    parts.append(
        f'<circle cx="{pcx:.1f}" cy="{pcy:.1f}" r="{prad - 5:.1f}" fill="none" '
        f'stroke="#888" stroke-width="0.8" stroke-dasharray="4 3"/>'
    )
    parts.append(
        f'<line x1="{pcx - prad:.1f}" y1="{pcy:.1f}" x2="{pcx + prad:.1f}" '
        f'y2="{pcy:.1f}" stroke="#333" marker-start="url(#arrow)" '
        f'marker-end="url(#arrow)"/>'
    )
    parts.append(_text(pcx, pcy - 8, f"Ø{D:g} mm", 11, "middle"))

    # ---- title block ----------------------------------------------------
    tb_x, tb_y, tb_w, tb_h = 40.0, 560.0, 820.0, 95.0
    parts.append(
        f'<rect x="{tb_x}" y="{tb_y}" width="{tb_w}" height="{tb_h}" '
        f'fill="#ffffff" stroke="#1f3b5c" stroke-width="1.2"/>'
    )
    parts.append(f'<line x1="{tb_x}" y1="{tb_y + 30}" x2="{tb_x + tb_w}" y2="{tb_y + 30}" stroke="#1f3b5c"/>')
    parts.append(f'<line x1="{tb_x}" y1="{tb_y + 62}" x2="{tb_x + tb_w}" y2="{tb_y + 62}" stroke="#1f3b5c"/>')
    parts.append(f'<line x1="{tb_x + 450}" y1="{tb_y}" x2="{tb_x + 450}" y2="{tb_y + tb_h}" stroke="#1f3b5c"/>')
    project = spec.project
    parts.append(_text(tb_x + 10, tb_y + 20, project.name, 12, weight="bold"))
    parts.append(_text(tb_x + 10, tb_y + 50, f"Document: {project.document_no or '-'}", 10))
    parts.append(_text(tb_x + 10, tb_y + 82, "GENERAL ARRANGEMENT DRAWING", 11, weight="bold"))
    parts.append(_text(tb_x + 460, tb_y + 20, f"Customer: {project.customer or '-'}", 10))
    parts.append(_text(tb_x + 460, tb_y + 50, f"Rev: {project.revision}    Date: {project.date or '-'}", 10))
    parts.append(_text(tb_x + 460, tb_y + 82, "Designed to EN 13121-3:2008+A1:2010", 10))
    parts.append(_text(tb_x + 10, tb_y + 78 - 60, "", 10))

    parts.append("</svg>")
    return "\n".join(parts)
