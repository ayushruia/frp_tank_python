import zipfile
from io import BytesIO

from tankdesigner.docx_export import DOCX_MIME, build_quotation_docx
from tankdesigner.service import default_spec, run_design


def _document_bytes(**quotation) -> bytes:
    result = run_design(default_spec())
    return build_quotation_docx(
        result.to_dict(), result.pricing.to_dict(), quotation or {}
    )


def test_docx_is_a_valid_ooxml_package():
    data = _document_bytes()
    assert data[:2] == b"PK"
    with zipfile.ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        assert "[Content_Types].xml" in names
        assert "_rels/.rels" in names
        assert "word/document.xml" in names
        document = archive.read("word/document.xml").decode("utf-8")
    assert document.startswith('<?xml version="1.0"')
    assert "<w:document" in document
    assert "<w:sectPr>" in document


def test_docx_contains_editable_quotation_fields():
    data = _document_bytes(
        customer="ACME Tanks",
        reference="Q-42",
        terms=["First custom term", "Second custom term"],
        order_value=1234.5,
        notes="Special note",
    )
    with zipfile.ZipFile(BytesIO(data)) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "QUOTATION" in document
    assert "ACME Tanks" in document
    assert "Q-42" in document
    assert "First custom term" in document
    assert "Second custom term" in document
    assert "1,234.50" in document
    assert "Special note" in document


def test_docx_uses_default_terms_when_missing():
    data = _document_bytes()
    with zipfile.ZipFile(BytesIO(data)) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "Quotation validity" in document


def test_docx_mime_type_constant():
    assert DOCX_MIME.endswith("wordprocessingml.document")


def test_docx_quotation_quantity():
    result = run_design(default_spec())
    quantity = 3
    data = build_quotation_docx(
        result.to_dict(),
        result.pricing.to_dict(),
        {"quantity": quantity, "order_value": 3000.0},
    )
    with zipfile.ZipFile(BytesIO(data)) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "Quantity: 3" in document
    assert "3,000.00" in document
    assert "3 tanks" in document
    fabrication = sum(s.subtotal for s in result.pricing.section_costs)
    fabrication += result.pricing.overhead + result.pricing.margin
    assert f"{fabrication * quantity:,.2f}" in document


def test_docx_quotation_hides_overhead_and_margin():
    result = run_design(default_spec())
    data = build_quotation_docx(result.to_dict(), result.pricing.to_dict(), {})
    with zipfile.ZipFile(BytesIO(data)) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "Overhead and margin" not in document
