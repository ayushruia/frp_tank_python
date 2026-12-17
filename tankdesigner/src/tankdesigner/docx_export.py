"""Minimal Word (.docx) export for the quotation.

A .docx is a zip archive of OOXML parts; this module writes the three parts
needed for a valid document ([Content_Types].xml, _rels/.rels and
word/document.xml) with paragraphs and bordered tables.  Keeping it
hand-written avoids a runtime dependency that would also have to be
bundled into the Windows executable.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from .models import ProjectInfo, TankSpec
from .pricing import pricing_from_dict
from .reports import DEFAULT_QUOTATION_TERMS

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

RELATIONSHIPS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)

_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _run(value: str, bold: bool = False, size: int | None = None) -> str:
    props = ""
    if bold:
        props += "<w:b/>"
    if size:
        props += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return (
        f'<w:r>{rpr}<w:t xml:space="preserve">{escape(str(value))}</w:t></w:r>'
    )


def _paragraph(
    value: str = "",
    bold: bool = False,
    size: int | None = None,
    align: str | None = None,
    after: int | None = None,
) -> str:
    props = ""
    if align or after:
        props = "<w:pPr>"
        if after:
            props += f'<w:spacing w:after="{after}"/>'
        if align:
            props += f'<w:jc w:val="{align}"/>'
        props += "</w:pPr>"
    return f"<w:p>{props}{_run(value, bold=bold, size=size)}</w:p>"


def _cell(value: str, width: int, bold: bool = False, align: str | None = None) -> str:
    return (
        f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
        f"{_paragraph(value, bold=bold, size=20, align=align)}</w:tc>"
    )


def _table(rows: list[tuple], widths: tuple[int, ...]) -> str:
    borders = "".join(
        f'<w:{edge} w:val="single" w:sz="4" w:color="CFD8E3"/>'
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    body = []
    for row in rows:
        cells = []
        for index, value in enumerate(row):
            bold = index == 0 or index == len(row) - 1 and str(row[0]).startswith("Grand")
            align = "right" if index == len(row) - 1 and index != 0 else None
            cells.append(_cell(str(value), widths[index], bold=bold, align=align))
        body.append(f"<w:tr>{''.join(cells)}</w:tr>")
    return (
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
        f"<w:tblBorders>{borders}</w:tblBorders></w:tblPr>"
        f"{''.join(body)}</w:tbl>"
    )


def build_quotation_docx(
    result_dict: dict,
    pricing_dict: dict,
    quotation: dict | None = None,
) -> bytes:
    project = ProjectInfo.from_dict(result_dict.get("project"))
    spec = TankSpec.from_dict(result_dict.get("input") or {})
    pricing = pricing_from_dict(pricing_dict)
    q = dict(quotation or {})
    currency = pricing.currency
    quantity = max(1, int(q.get("quantity") or 1))
    order_value = q.get("order_value")
    if order_value is None:
        order_value = pricing.grand_total * quantity
    terms = q.get("terms") or DEFAULT_QUOTATION_TERMS

    D = float(spec.diameter_mm)
    H = float(spec.shell_height_mm)
    top = "flat top cover" if spec.top_type == "flat_cover" else "open top"
    scope = (
        f"GRP vertical cylindrical tank with flat supported bottom and {top}, "
        f"Ø{D:,.0f} mm x {H:,.0f} mm shell height, design pressure "
        f"{spec.design_pressure_bar:g} bar, design temperature "
        f"{spec.design_temperature_c:g} °C. Designed and validated to "
        "EN 13121-3:2008+A1:2010. "
        f"Quantity: {quantity}."
    )

    parts: list[str] = [
        _paragraph("QUOTATION", bold=True, size=36, after=120),
        _paragraph(project.vendor or "GRP Tank Manufacturing Co.", bold=True, size=22),
        _paragraph(project.location, size=20, after=240),
    ]
    if q.get("reference") or project.document_no:
        parts.append(_paragraph(f"Ref.: {q.get('reference') or project.document_no}"))
    if q.get("date") or project.date:
        parts.append(_paragraph(f"Date: {q.get('date') or project.date}"))
    if q.get("customer") or project.customer:
        parts.append(_paragraph(f"Customer: {q.get('customer') or project.customer}"))
    if q.get("attention"):
        parts.append(_paragraph(f"Kind attention: {q.get('attention')}"))
    parts.append(_paragraph("", after=120))

    parts.append(_paragraph("1. Scope", bold=True, size=24, after=80))
    parts.append(_paragraph(scope, after=160))

    parts.append(_paragraph("2. Price summary", bold=True, size=24, after=80))
    fabrication = sum(section.subtotal for section in pricing.section_costs)
    rows: list[tuple] = [
        ("Tank fabrication - laminate, labour and consumables", f"{fabrication * quantity:,.2f}"),
    ]
    for line in pricing.accessory_lines:
        if line.hidden:
            continue
        quantity_label = f" (x {line.quantity:g})" if line.quantity != 1 else ""
        rows.append((f"Accessory: {line.item}{quantity_label}", f"{line.amount * quantity:,.2f}"))
    rows.extend(
        [
            ("Packing", f"{pricing.packing * quantity:,.2f}"),
            ("Freight", f"{pricing.freight * quantity:,.2f}"),
            ("Overhead and margin", f"{(pricing.overhead + pricing.margin) * quantity:,.2f}"),
            ("Subtotal before tax", f"{pricing.subtotal_before_tax * quantity:,.2f}"),
            (f"Tax ({spec.pricing.tax_pct:g} %)", f"{pricing.tax * quantity:,.2f}"),
            (f"Grand total{' (' + str(quantity) + ' tanks)' if quantity > 1 else ''}", f"{order_value:,.2f}"),
        ]
    )
    parts.append(_table(rows, (6500, 2200)))
    parts.append(_paragraph(f"All amounts in {currency}.", size=18, after=160))

    parts.append(_paragraph("3. Terms and conditions", bold=True, size=24, after=80))
    for index, term in enumerate(terms, start=1):
        parts.append(_paragraph(f"{index}. {term}", size=20, after=40))

    if q.get("notes"):
        parts.append(_paragraph("Notes", bold=True, size=24, after=80))
        parts.append(_paragraph(q["notes"], after=160))

    parts.append(_paragraph("", after=240))
    parts.append(
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tr>'
        + _cell("Prepared by", 4400)
        + _cell("Customer acceptance", 4400)
        + "</w:tr></w:tbl>"
    )

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<w:document {_NS}><w:body>"
        + "".join(parts)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/>'
        "</w:sectPr></w:body></w:document>"
    )
    return _package(document)


def _package(document: str) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", RELATIONSHIPS)
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()
