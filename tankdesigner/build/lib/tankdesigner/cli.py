"""Command line interface.

    tankdesigner design   --spec tank.json --out ./out
    tankdesigner validate --spec tank.json
    tankdesigner quote    --spec tank.json --out ./out
    tankdesigner web      --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import TankSpec
from .reports import render_design_report, render_pricing_report, render_quotation
from .service import SpecError, auto_design, default_spec, run_design


def _load_spec(path: str) -> TankSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return TankSpec.from_dict(data)


def _write_reports(result, out_dir: Path, templates_dir: str | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    design_path = out_dir / "design_report.html"
    design_path.write_text(render_design_report(result, templates_dir), encoding="utf-8")
    written.append(design_path)

    if result.pricing is not None:
        pricing_path = out_dir / "pricing_report.html"
        pricing_path.write_text(render_pricing_report(result, templates_dir), encoding="utf-8")
        written.append(pricing_path)
        quotation_path = out_dir / "quotation.html"
        quotation_path.write_text(render_quotation(result, templates_dir), encoding="utf-8")
        written.append(quotation_path)

    if result.gad_svg:
        gad_path = out_dir / "gad.svg"
        gad_path.write_text(result.gad_svg, encoding="utf-8")
        written.append(gad_path)

    json_path = out_dir / "result.json"
    json_path.write_text(
        json.dumps(result.to_dict(), indent=2), encoding="utf-8"
    )
    written.append(json_path)
    return written


def _print_summary(result) -> None:
    status = "ELIGIBLE" if result.overall_pass else "NOT ELIGIBLE"
    failed = [c for c in result.checks if not c.passed and not c.advisory]
    advisory = [c for c in result.checks if not c.passed and c.advisory]
    passed = len(result.checks) - len(failed) - len(advisory)
    print(f"Design status: {status}  ({passed}/{len(result.checks)} checks passed, "
          f"{len(advisory)} advisory)")
    for check in failed:
        print(f"  FAIL {check.check_id} [{check.section}] {check.title}: "
              f"actual {check.actual:.4g} {check.unit} vs required {check.required:.4g} {check.unit}")
    for check in advisory:
        print(f"  ADVISORY {check.check_id} [{check.section}] {check.title}: "
              f"actual {check.actual:.4g} {check.unit} vs required {check.required:.4g} {check.unit}")
    if result.pricing is not None:
        print(
            f"Quoted total: {result.pricing.grand_total:,.2f} "
            f"{result.spec.pricing.currency}"
        )


def _cmd_design(args: argparse.Namespace) -> int:
    spec = _load_spec(args.spec)
    try:
        if args.auto_design:
            spec, result, rounds = auto_design(spec)
            print(f"auto-design: {rounds} thickening round(s) applied")
        else:
            result = run_design(
                spec, include_pricing=not args.no_pricing, include_gad=not args.no_gad
            )
    except SpecError as exc:
        for error in exc.errors:
            print(f"error: {error}", file=sys.stderr)
        return 2
    written = _write_reports(result, Path(args.out), args.templates)
    _print_summary(result)
    for path in written:
        print(f"wrote {path}")
    return 0 if result.overall_pass or args.allow_fail else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    spec = _load_spec(args.spec)
    try:
        result = run_design(spec, include_pricing=False, include_gad=False)
    except SpecError as exc:
        for error in exc.errors:
            print(f"error: {error}", file=sys.stderr)
        return 2
    for check in result.checks:
        flag = "PASS" if check.passed else ("WARN" if check.advisory else "FAIL")
        actual = "-" if check.actual is None else f"{check.actual:.4g}"
        required = "-" if check.required is None else f"{check.required:.4g}"
        print(f"[{flag}] {check.check_id:<16} {check.clause:<24} "
              f"actual {actual:>10} {check.unit:<5} required {required:>10}")
    _print_summary(result)
    return 0 if result.overall_pass else 1


def _cmd_quote(args: argparse.Namespace) -> int:
    spec = _load_spec(args.spec)
    try:
        result = run_design(spec, include_pricing=True, include_gad=False)
    except SpecError as exc:
        for error in exc.errors:
            print(f"error: {error}", file=sys.stderr)
        return 2
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "quotation.html"
    path.write_text(render_quotation(result, args.templates), encoding="utf-8")
    print(f"Quotation total: {result.pricing.grand_total:,.2f} {spec.pricing.currency}")
    print(f"wrote {path}")
    if args.word:
        from .docx_export import build_quotation_docx
        from .reports import DEFAULT_QUOTATION_TERMS

        word_path = out_dir / "quotation.docx"
        word_path.write_bytes(
            build_quotation_docx(
                result.to_dict(),
                result.pricing.to_dict(),
                {"terms": DEFAULT_QUOTATION_TERMS},
            )
        )
        print(f"wrote {word_path}")
    return 0


def _cmd_default(args: argparse.Namespace) -> int:
    spec = default_spec()
    text = json.dumps(spec.to_dict(), indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    import uvicorn

    if args.open:
        import threading
        import webbrowser

        host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
        url = f"http://{host}:{args.port}"
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    uvicorn.run("tankdesigner.web:app", host=args.host, port=args.port, reload=False)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tankdesigner",
        description="GRP tank design, validation and pricing (EN 13121-3:2008+A1:2010)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    design = sub.add_parser("design", help="run the full design and write reports")
    design.add_argument("--spec", required=True, help="input specification JSON")
    design.add_argument("--out", default="out", help="output directory")
    design.add_argument("--templates", default=None, help="custom template directory")
    design.add_argument("--no-pricing", action="store_true")
    design.add_argument("--no-gad", action="store_true")
    design.add_argument(
        "--auto-design",
        action="store_true",
        help="thicken failing sections symmetrically until all checks pass",
    )
    design.add_argument("--allow-fail", action="store_true", help="exit 0 even if checks fail")
    design.set_defaults(func=_cmd_design)

    validate = sub.add_parser("validate", help="run checks and print the results")
    validate.add_argument("--spec", required=True)
    validate.set_defaults(func=_cmd_validate)

    quote = sub.add_parser("quote", help="write only the customer quotation")
    quote.add_argument("--spec", required=True)
    quote.add_argument("--out", default="out")
    quote.add_argument("--templates", default=None)
    quote.add_argument("--word", action="store_true", help="also write quotation.docx")
    quote.set_defaults(func=_cmd_quote)

    default = sub.add_parser("default-spec", help="print or save a complete example spec")
    default.add_argument("--out", default=None)
    default.set_defaults(func=_cmd_default)

    web = sub.add_parser("web", help="run the web interface")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8000)
    web.add_argument(
        "--open", action="store_true", help="open the browser when the server starts"
    )
    web.set_defaults(func=_cmd_web)

    return parser


def _default_argv(argv: list[str]) -> list[str]:
    """In the frozen Windows exe, a double-click (no arguments) opens the UI."""
    if not argv and getattr(sys, "frozen", False):
        return ["web", "--open"]
    return argv


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = build_parser()
    args = parser.parse_args(_default_argv(argv))
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
