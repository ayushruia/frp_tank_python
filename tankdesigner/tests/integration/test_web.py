import pytest
from fastapi.testclient import TestClient

from tankdesigner.models import Layer
from tankdesigner.service import default_spec
from tankdesigner.web import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture()
def payload():
    return default_spec().to_dict()


def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "GRP Tank Designer" in response.text


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "EN 13121" in body["standard"]


def test_default_spec_endpoint(client):
    response = client.get("/api/default-spec")
    assert response.status_code == 200
    body = response.json()
    assert body["diameter_mm"] == 2000.0
    assert "shell" in body["sections"]


def test_design_endpoint(client, payload):
    response = client.post("/api/design", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["overall_pass"] is True
    assert len(body["sections"]) >= 3
    assert body["pricing"]["grand_total"] > 0
    assert any(c["check_id"] == "SHELL-HOOP" for c in body["checks"])


def test_design_endpoint_failing_design(client, payload):
    payload["sections"]["shell"] = [
        {"reinforcement": "CSM", "mass_kg_m2": 0.45, "count": 1}
    ]
    response = client.post("/api/design", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["overall_pass"] is False
    failed = [c for c in body["checks"] if not c["passed"]]
    assert failed


def test_invalid_spec_returns_422(client, payload):
    payload["diameter_mm"] = 0
    response = client.post("/api/design", json=payload)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_reports_endpoints(client, payload):
    for kind, marker in (
        ("design", "Design &amp; Validation Report"),
        ("pricing", "Pricing Report"),
        ("quotation", "QUOTATION"),
    ):
        response = client.post(f"/api/reports/{kind}", json=payload)
        assert response.status_code == 200, kind
        assert marker in response.text, kind


def test_unknown_report(client, payload):
    assert client.post("/api/reports/nope", json=payload).status_code == 404


def test_gad_endpoint(client, payload):
    response = client.post("/api/gad.svg", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.text.startswith("<svg")


def test_accessories_reflected_in_pricing(client, payload):
    payload["accessories"] = [
        {"name": "Cage ladder", "quantity": 1, "unit_price": 12345.0}
    ]
    response = client.post("/api/design", json=payload)
    body = response.json()
    assert body["pricing"]["accessories_total"] == 12345.0


def test_suggest_endpoint(client, payload):
    payload["sections"]["shell"] = [
        {"reinforcement": "CSM", "mass_kg_m2": 0.45, "count": 1}
    ]
    response = client.post("/api/suggest", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["overall_pass"] is True
    assert body["rounds"] >= 1
    assert len(body["spec"]["sections"]["shell"]) > 1


def test_suggest_endpoint_rejects_invalid(client, payload):
    payload["diameter_mm"] = 0
    assert client.post("/api/suggest", json=payload).status_code == 422


def test_multiple_resins_payload(client, payload):
    payload["resins"].append(
        {
            "name": "Furane barrier",
            "kind": "furane",
            "density_kg_m3": 1250.0,
            "hdt_c": 90.0,
            "elongation_at_break_pct": 1.5,
        }
    )
    payload["sections"]["shell"][0]["resin"] = "Furane barrier"
    response = client.post("/api/design", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["input"]["resins"][1]["name"] == "Furane barrier"
    assert body["sections"][0]["laminate"]["layers"][0]["resin"] == "Furane barrier"


def test_cache_headers_prevent_stale_assets(client):
    assert client.get("/").headers["cache-control"] == "no-store"
    assert "no-cache" in client.get("/static/app.js").headers["cache-control"]


def test_extra_sections_in_payload(client, payload):
    payload["extra_sections"] = [
        {
            "name": "Ring A",
            "kind": "stiffener_ring",
            "layers": [{"reinforcement": "CSM", "mass_kg_m2": 0.45, "count": 4}],
            "count": 1,
            "ring_width_mm": 120.0,
        }
    ]
    response = client.post("/api/design", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert any(s["name"] == "Ring A" for s in body["sections"])


def test_render_pricing_endpoint(client, payload):
    design = client.post("/api/design", json=payload).json()
    pricing = design["pricing"]
    pricing["grand_total"] += 1000.0
    response = client.post(
        "/api/render/pricing",
        json={"result": design, "pricing": pricing, "quotation": {}},
    )
    assert response.status_code == 200
    assert f"{pricing['grand_total']:,.2f}" in response.text


def test_render_quotation_endpoint(client, payload):
    design = client.post("/api/design", json=payload).json()
    quotation = {
        "customer": "Test Customer",
        "terms": ["Term A"],
        "order_value": 123.0,
    }
    response = client.post(
        "/api/render/quotation",
        json={"result": design, "pricing": design["pricing"], "quotation": quotation},
    )
    assert response.status_code == 200
    assert "Test Customer" in response.text
    assert "Term A" in response.text
    assert "123.00" in response.text


def test_render_unknown_document(client, payload):
    assert client.post("/api/render/nope", json={}).status_code == 404


def test_quotation_defaults_endpoint(client):
    response = client.get("/api/quotation-defaults")
    assert response.status_code == 200
    assert response.json()["terms"]


def test_render_quotation_docx_endpoint(client, payload):
    design = client.post("/api/design", json=payload).json()
    quotation = {"customer": "Word Customer", "terms": ["Word term"], "order_value": 55.0}
    response = client.post(
        "/api/render/quotation.docx",
        json={"result": design, "pricing": design["pricing"], "quotation": quotation},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml"
    )
    assert response.content[:2] == b"PK"


def test_health_aliases(client):
    for path in ("/api/health", "/health", "/Health", "/healthz"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.json()["status"] == "ok"


def test_suggest_horizontal_without_bottom_section(client, payload):
    payload["tank_type"] = "horizontal"
    for key in ("bottom", "knuckle", "top"):
        payload["sections"].pop(key, None)
    response = client.post("/api/suggest", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["result"]["sections"]


def test_design_horizontal_without_bottom_section(client, payload):
    payload["tank_type"] = "horizontal"
    for key in ("bottom", "knuckle", "top"):
        payload["sections"].pop(key, None)
    response = client.post("/api/design", json=payload)
    assert response.status_code == 200, response.text
