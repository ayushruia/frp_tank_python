import json
from pathlib import Path

from tankdesigner.cli import main
from tankdesigner.models import Layer
from tankdesigner.service import default_spec


def _write_spec(path: Path, spec=None) -> Path:
    path.write_text(json.dumps((spec or default_spec()).to_dict()), encoding="utf-8")
    return path


def test_design_command_writes_all_outputs(tmp_path):
    spec_path = _write_spec(tmp_path / "spec.json")
    out = tmp_path / "out"
    assert main(["design", "--spec", str(spec_path), "--out", str(out)]) == 0
    for name in (
        "design_report.html",
        "pricing_report.html",
        "quotation.html",
        "gad.svg",
        "result.json",
    ):
        assert (out / name).exists(), name
    result = json.loads((out / "result.json").read_text())
    assert result["overall_pass"] is True


def test_design_command_no_pricing_no_gad(tmp_path):
    spec_path = _write_spec(tmp_path / "spec.json")
    out = tmp_path / "out"
    assert (
        main(
            [
                "design",
                "--spec",
                str(spec_path),
                "--out",
                str(out),
                "--no-pricing",
                "--no-gad",
            ]
        )
        == 0
    )
    assert (out / "design_report.html").exists()
    assert not (out / "pricing_report.html").exists()
    assert not (out / "gad.svg").exists()


def test_validate_command_passes(tmp_path):
    spec_path = _write_spec(tmp_path / "spec.json")
    assert main(["validate", "--spec", str(spec_path)]) == 0


def test_validate_command_fails_for_thin_shell(tmp_path):
    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45)]
    spec_path = _write_spec(tmp_path / "spec.json", spec)
    assert main(["validate", "--spec", str(spec_path)]) == 1


def test_design_failure_exit_code_and_allow_fail(tmp_path):
    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45)]
    spec_path = _write_spec(tmp_path / "spec.json", spec)
    out = tmp_path / "out"
    assert main(["design", "--spec", str(spec_path), "--out", str(out)]) == 1
    out2 = tmp_path / "out2"
    assert (
        main(
            ["design", "--spec", str(spec_path), "--out", str(out2), "--allow-fail"]
        )
        == 0
    )


def test_invalid_spec_returns_two(tmp_path):
    spec = default_spec()
    spec.diameter_mm = -5
    spec_path = _write_spec(tmp_path / "spec.json", spec)
    assert main(["validate", "--spec", str(spec_path)]) == 2


def test_quote_command(tmp_path):
    spec_path = _write_spec(tmp_path / "spec.json")
    out = tmp_path / "quotes"
    assert main(["quote", "--spec", str(spec_path), "--out", str(out)]) == 0
    assert (out / "quotation.html").exists()


def test_default_spec_command(tmp_path, capsys):
    assert main(["default-spec"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["diameter_mm"] == 2000.0

    target = tmp_path / "example.json"
    assert main(["default-spec", "--out", str(target)]) == 0
    assert json.loads(target.read_text())["shell_height_mm"] == 3000.0


def test_python_m_invocation():
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, "-m", "tankdesigner", "default-spec"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["diameter_mm"] == 2000.0


def test_design_command_auto_design(tmp_path):
    spec = default_spec()
    spec.sections["shell"] = [Layer("CSM", 0.45, count=1)]
    spec_path = _write_spec(tmp_path / "spec.json", spec)
    out = tmp_path / "out"
    assert (
        main(["design", "--spec", str(spec_path), "--out", str(out), "--auto-design"])
        == 0
    )
    result = json.loads((out / "result.json").read_text())
    assert result["overall_pass"] is True


def test_default_argv_for_frozen_exe(monkeypatch):
    import sys

    from tankdesigner.cli import _default_argv

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert _default_argv([]) == ["web", "--open"]
    assert _default_argv(["validate", "--spec", "x.json"]) == ["validate", "--spec", "x.json"]


def test_default_argv_for_normal_cli():
    from tankdesigner.cli import _default_argv

    assert _default_argv([]) == []


def test_web_open_flag_is_parsed():
    from tankdesigner.cli import build_parser

    args = build_parser().parse_args(["web", "--open", "--port", "9000"])
    assert args.open is True
    assert args.port == 9000


def test_quote_command_word_output(tmp_path):
    spec_path = _write_spec(tmp_path / "spec.json")
    out = tmp_path / "quotes"
    assert main(["quote", "--spec", str(spec_path), "--out", str(out), "--word"]) == 0
    assert (out / "quotation.html").exists()
    word = out / "quotation.docx"
    assert word.exists()
    assert word.read_bytes()[:2] == b"PK"
