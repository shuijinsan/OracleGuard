"""P0 regression suite for v3 trusted verification boundary."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.compare import compare_kill_sets, method_C, method_DE  # noqa: E402
from oracle_guard.integrity import (  # noqa: E402
    build_verification_manifest, sha_text, verify_verification_manifest,
)
from oracle_guard.runner import RunSpec, run_suite  # noqa: E402
from oracle_guard.verify_cmd import verify  # noqa: E402


# ---------- compare expected-set semantics ----------

def test_both_sides_missing_expected_id_is_inconclusive():
    r = compare_kill_sets({"M1": "KILLED"}, {"M1": "KILLED"}, expected_ids=["M1", "M2"])
    assert r.decision == "INCONCLUSIVE"
    assert r.missing_from_runs == ["M2"]
    assert r.input_integrity_failed is True


def test_extra_id_is_inconclusive():
    r = compare_kill_sets({"M1": "KILLED", "MX": "SURVIVED"},
                          {"M1": "KILLED", "MX": "SURVIVED"}, expected_ids=["M1"])
    assert r.decision == "INCONCLUSIVE"
    assert r.extra_ids == ["MX"]
    assert method_C({"M1": "KILLED", "MX": "SURVIVED"},
                    {"M1": "KILLED", "MX": "SURVIVED"}, expected_ids=["M1"]) == "UNKNOWN"


def test_empty_expected_set_cannot_pass():
    r = compare_kill_sets({}, {}, expected_ids=[])
    assert r.decision == "INCONCLUSIVE"
    assert r.input_integrity_failed is True
    assert method_DE({}, {}, expected_ids=set()) == "UNKNOWN"


def test_verified_lost_wins_over_runtime_incomplete():
    r = compare_kill_sets(
        {"M1": "KILLED", "M2": "KILLED"},
        {"M1": "SURVIVED", "M2": "ERROR"},
        expected_ids=["M1", "M2"],
    )
    assert r.decision == "REGRESSION"
    assert r.lost == ["M1"]
    assert "runtime evidence incomplete" in r.reason


# ---------- verification manifest ----------

def _tiny_case(tmp: Path, t1_body: str):
    base = tmp / "toy_base.py"
    base.write_text("def toy(x):\n    return x + 1\n", encoding="utf-8")
    t0 = tmp / "test_t0.py"
    t0.write_text("from toy_base import toy\ndef test_t0():\n    assert toy(1) == 2\n", encoding="utf-8")
    t1 = tmp / "test_t1.py"
    t1.write_text(t1_body, encoding="utf-8")
    code = "def toy(x):\n    return x - 1\n"
    mf = tmp / "mutants.json"
    mf.write_text(json.dumps({"records": [{
        "mutant_id": "TM1", "function": "toy", "status": "valid", "source": "operator",
        "replacement_code": code, "mutant_code_hash": sha_text(code),
        "fault_description": "plus to minus",
    }]}), encoding="utf-8")
    return base, t0, t1, mf


def test_freeze_and_verify_manifest_ok_and_hash_mismatch(tmp_path):
    base, t0, t1, mf = _tiny_case(tmp_path, "from toy_base import toy\ndef test_t1():\n    assert toy(2) == 3\n")
    out = tmp_path / "vm.json"
    r = build_verification_manifest(tmp_path, base, "toy", t0, t1, mf, out)
    assert r.ok, r.failures
    assert verify_verification_manifest(out, tmp_path).ok

    raw = json.loads(out.read_text(encoding="utf-8"))
    raw["baseline"]["sha256_bytes"] = "0" * 64
    out.write_text(json.dumps(raw), encoding="utf-8")
    bad = verify_verification_manifest(out, tmp_path)
    assert not bad.ok
    assert any("baseline" in f for f in bad.failures)


def test_rejects_empty_and_duplicate_expected_ids(tmp_path):
    base, t0, t1, mf = _tiny_case(tmp_path, "from toy_base import toy\ndef test_t1():\n    assert toy(2) == 3\n")
    out = tmp_path / "vm.json"
    build_verification_manifest(tmp_path, base, "toy", t0, t1, mf, out)
    raw = json.loads(out.read_text(encoding="utf-8"))
    raw["expected_mutant_ids"] = []
    out.write_text(json.dumps(raw), encoding="utf-8")
    assert not verify_verification_manifest(out, tmp_path).ok

    raw["expected_mutant_ids"] = ["TM1", "TM1"]
    out.write_text(json.dumps(raw), encoding="utf-8")
    assert not verify_verification_manifest(out, tmp_path).ok


# ---------- unified executor ----------

def _spec(tmp: Path, test_body: str):
    base = tmp / "toy_base.py"
    base.write_text("def toy(x):\n    return x + 1\n", encoding="utf-8")
    test = tmp / "test_suite.py"
    test.write_text(test_body, encoding="utf-8")
    return RunSpec(baseline=base, function="toy", test_file=test, workdir=tmp / "wd")


def test_stale_junit_is_not_read(tmp_path):
    spec = _spec(tmp_path, "from toy_base import toy\ndef test_ok():\n    assert toy(1) == 2\n")
    spec.workdir.mkdir()
    (spec.workdir / "junit.xml").write_text(
        '<testsuite tests="1" failures="1" errors="0" skipped="0"/>', encoding="utf-8")
    r = run_suite(spec)
    assert r.status == "SURVIVED"
    assert r.failures == 0
    assert b'failures="1"' not in r.junit_bytes


def test_all_skipped_is_inconclusive(tmp_path):
    spec = _spec(tmp_path, "import pytest\n@pytest.mark.skip(reason='x')\ndef test_skip():\n    assert True\n")
    r = run_suite(spec)
    assert r.status == "INCONCLUSIVE"
    assert r.skipped == r.tests


def test_collection_error_is_error_not_kill(tmp_path):
    spec = _spec(tmp_path, "def test_bad(:\n    pass\n")
    r = run_suite(spec)
    assert r.status == "ERROR"


def test_non_assertion_failure_is_error_not_kill(tmp_path):
    spec = _spec(tmp_path, "from toy_base import toy\ndef test_raise():\n    raise ValueError('boom')\n")
    r = run_suite(spec)
    assert r.status == "ERROR"


def test_corrupt_junit_is_inconclusive(monkeypatch, tmp_path):
    spec = _spec(tmp_path, "from toy_base import toy\ndef test_ok():\n    assert toy(1) == 2\n")

    def fake_run(*args, **kwargs):
        wd = Path(kwargs["cwd"])
        (wd / "junit.xml").write_text("<not-xml", encoding="utf-8")
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    monkeypatch.setattr("oracle_guard.runner.subprocess.run", fake_run)
    assert run_suite(spec).status == "INCONCLUSIVE"


def test_timeout_is_not_kill(monkeypatch, tmp_path):
    spec = _spec(tmp_path, "from toy_base import toy\ndef test_ok():\n    assert toy(1) == 2\n")

    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="pytest", timeout=1)

    monkeypatch.setattr("oracle_guard.runner.subprocess.run", fake_run)
    assert run_suite(spec).status == "TIMEOUT"


# ---------- verify exit codes ----------

def _verify_args(tmp: Path, t1_body: str, out: Path):
    base, t0, t1, mf = _tiny_case(tmp, t1_body)
    return argparse.Namespace(
        manifest=None, baseline=str(base), function="toy", old_tests=str(t0),
        new_tests=str(t1), mutants=str(mf), out=str(out),
    )


def _inside_results(name: str) -> Path:
    d = ROOT / "results" / "runs" / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def test_verify_exit_zero_for_both_detecting():
    with tempfile.TemporaryDirectory(prefix="og_p0_pass_", dir=ROOT / "results" / "runs") as td:
        tmp = Path(td)
        args = _verify_args(tmp, "from toy_base import toy\ndef test_t1():\n    assert toy(2) == 3\n", tmp / "out_pass")
        assert verify(args) == 0


def test_verify_exit_one_for_lost():
    with tempfile.TemporaryDirectory(prefix="og_p0_reg_", dir=ROOT / "results" / "runs") as td:
        tmp = Path(td)
        args = _verify_args(tmp, "def test_smoke():\n    assert True\n", tmp / "out_reg")
        assert verify(args) == 1


def test_verify_exit_two_when_t1_fails_baseline():
    with tempfile.TemporaryDirectory(prefix="og_p0_inc_", dir=ROOT / "results" / "runs") as td:
        tmp = Path(td)
        args = _verify_args(tmp, "from toy_base import toy\ndef test_t1():\n    assert toy(1) == 99\n", tmp / "out_inc")
        assert verify(args) == 2
