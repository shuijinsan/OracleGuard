from __future__ import annotations

import json
from types import SimpleNamespace

from oracle_guard import preflight


def _write_manifest(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "function": "natural_list",
                "baseline": {"path": "baseline.py"},
                "tests": {
                    "t0": {"path": "t0.py"},
                    "t1": {"path": "t1.py"},
                },
                "aux_modules": [],
            }
        ),
        encoding="utf-8",
    )
    return manifest


def _result(status="SURVIVED", **overrides):
    data = {
        "status": status,
        "exit_code": 0 if status == "SURVIVED" else 1,
        "tests": 8,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "elapsed_ms": 12,
        "junit_error": "",
        "failure_evidence": [],
        "stderr": "",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_runtime_preflight_runs_both_sides_when_integrity_ok(tmp_path, monkeypatch):
    manifest = _write_manifest(tmp_path)

    class Integrity:
        ok = True
        checked = 30
        failures = []

    calls = []

    def fake_run_suite(spec):
        calls.append(spec.test_file.name)
        return _result()

    monkeypatch.setattr(preflight, "verify_verification_manifest", lambda path, root: Integrity())
    monkeypatch.setattr(preflight, "run_suite", fake_run_suite)

    result = preflight.runtime_preflight(manifest, tmp_path)

    assert result["ok"] is True
    assert result["stage"] == "runtime"
    assert result["checked"] == 30
    assert calls == ["t0.py", "t1.py"]
    assert result["checks"]["t1"]["tests"] == 8


def test_runtime_preflight_reports_baseline_error(tmp_path, monkeypatch):
    manifest = _write_manifest(tmp_path)

    class Integrity:
        ok = True
        checked = 30
        failures = []

    def fake_run_suite(spec):
        if spec.test_file.name == "t1.py":
            return _result(
                "ERROR",
                exit_code=1,
                errors=1,
                junit_error="ParseError: bad XML",
                stderr="collection failed",
            )
        return _result()

    monkeypatch.setattr(preflight, "verify_verification_manifest", lambda path, root: Integrity())
    monkeypatch.setattr(preflight, "run_suite", fake_run_suite)

    result = preflight.runtime_preflight(manifest, tmp_path)

    assert result["ok"] is False
    assert result["checks"]["t0"]["ok"] is True
    assert result["checks"]["t1"]["ok"] is False
    assert "bad XML" in result["failures"][0]


def test_runtime_preflight_stops_on_integrity_failure(tmp_path, monkeypatch):
    manifest = _write_manifest(tmp_path)

    class Integrity:
        ok = False
        checked = 3
        failures = ["baseline: sha mismatch"]

    def forbidden_run_suite(spec):
        raise AssertionError("runtime tests must not run when integrity fails")

    monkeypatch.setattr(preflight, "verify_verification_manifest", lambda path, root: Integrity())
    monkeypatch.setattr(preflight, "run_suite", forbidden_run_suite)

    result = preflight.runtime_preflight(manifest, tmp_path)

    assert result["ok"] is False
    assert result["stage"] == "integrity"
    assert result["failures"] == ["baseline: sha mismatch"]
