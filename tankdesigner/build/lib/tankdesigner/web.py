"""FastAPI web interface for the tank designer.

The browser front end lives in ``static/``; this module exposes a small
JSON API around the same engine used by the CLI, so both interfaces stay
in sync.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import STANDARD_EDITION, __version__
from .docx_export import DOCX_MIME, build_quotation_docx
from .models import TankSpec
from .reports import DEFAULT_QUOTATION_TERMS, REPORT_TEMPLATES, render, render_edited
from .service import SpecError, auto_design, default_spec, run_design

STATIC_DIR = Path(__file__).parent / "static"


class NoCacheStaticFiles(StaticFiles):
    """Serve the single-page app assets with revalidation.

    Without this a long-lived browser tab can mix a cached index.html with
    a newer app.js (or vice versa), which surfaces as JS errors such as
    "Cannot set properties of null".
    """

    async def get_response(self, path: str, scope):  # type: ignore[override]
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


def _run(payload: dict, include_gad: bool = True):
    spec = TankSpec.from_dict(payload)
    try:
        return run_design(spec, include_pricing=True, include_gad=include_gad)
    except SpecError as exc:
        raise HTTPException(status_code=422, detail=exc.errors) from exc


def create_app() -> FastAPI:
    app = FastAPI(title="GRP Tank Designer", version=__version__)
    app.mount("/static", NoCacheStaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(
            (STATIC_DIR / "index.html").read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/health")
    @app.get("/health")
    @app.get("/Health")
    @app.get("/healthz")
    def health() -> dict:
        return {"status": "ok", "standard": STANDARD_EDITION, "version": __version__}

    @app.get("/api/default-spec")
    def default_spec_endpoint() -> dict:
        return default_spec().to_dict()

    @app.post("/api/design")
    def design(payload: dict) -> dict:
        result = _run(payload, include_gad=False)
        return result.to_dict()

    @app.post("/api/suggest")
    def suggest(payload: dict) -> dict:
        spec = TankSpec.from_dict(payload)
        errors = spec.validate()
        if errors:
            raise HTTPException(status_code=422, detail=errors)
        suggested, result, rounds = auto_design(spec)
        return {
            "rounds": rounds,
            "spec": suggested.to_dict(),
            "result": result.to_dict(),
        }

    @app.post("/api/gad.svg")
    def gad(payload: dict) -> Response:
        result = _run(payload, include_gad=True)
        return Response(content=result.gad_svg or "", media_type="image/svg+xml")

    @app.post("/api/render/quotation.docx")
    def render_quotation_word(payload: dict) -> Response:
        data = build_quotation_docx(
            payload.get("result") or {},
            payload.get("pricing") or {},
            payload.get("quotation") or {},
        )
        return Response(
            content=data,
            media_type=DOCX_MIME,
            headers={"Content-Disposition": 'attachment; filename="quotation.docx"'},
        )

    @app.post("/api/render/{kind}")
    def render_document(kind: str, payload: dict) -> HTMLResponse:
        if kind not in {"pricing", "quotation"}:
            raise HTTPException(status_code=404, detail=f"unknown document '{kind}'")
        return HTMLResponse(
            render_edited(
                kind,
                payload.get("result") or {},
                payload.get("pricing") or {},
                payload.get("quotation") or {},
            )
        )

    @app.get("/api/quotation-defaults")
    def quotation_defaults() -> dict:
        return {"terms": DEFAULT_QUOTATION_TERMS}

    @app.post("/api/reports/{kind}")
    def report(kind: str, payload: dict) -> HTMLResponse:
        if kind not in REPORT_TEMPLATES:
            raise HTTPException(status_code=404, detail=f"unknown report '{kind}'")
        result = _run(payload)
        return HTMLResponse(render(kind, result))

    return app


app = create_app()


def main() -> None:  # pragma: no cover
    import uvicorn

    uvicorn.run("tankdesigner.web:app", host="127.0.0.1", port=8000)
