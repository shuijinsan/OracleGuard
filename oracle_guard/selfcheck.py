"""Offline evidence replay for the distributed S01 acceptance fixture."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "results/verification_manifests/S01_natural_list.json"

# v3.3 release certificate scope. Agent MVP tests are intentionally separate:
# `pytest -q tests` runs both the 65 frozen core cases and Agent product tests.
CORE_TEST_FILES = [
    "tests/test_adaptive_v3.py",
    "tests/test_assurance.py",
    "tests/test_audit_v32.py",
    "tests/test_compare.py",
    "tests/test_mutants.py",
    "tests/test_p0_v3.py",
]
EXPECTED_CORE_TEST_COUNT = 65


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def outcome(xml, code, preflight=False):
    suite = ET.parse(xml).find(".//testsuite")
    require(suite is not None, f"missing testsuite: {xml}")
    cases = suite.findall("testcase")
    require(cases and len(cases) == int(suite.attrib["tests"]), f"incomplete cases: {xml}")
    failures = [c for c in cases if c.find("failure") is not None]
    errors = [c for c in cases if c.find("error") is not None]
    skipped = [c for c in cases if c.find("skipped") is not None]
    for key, observed in (("failures", failures), ("errors", errors), ("skipped", skipped)):
        require(int(suite.get(key, 0)) == len(observed), f"inconsistent {key}: {xml}")
    require(not errors and len(skipped) < len(cases), f"invalid test evidence: {xml}")
    if preflight:
        require(not skipped, f"skipped preflight: {xml}")
    if code == 0 and not failures:
        return "SURVIVED"
    require(code == 1 and failures and not preflight, f"unexpected failure: {xml}")
    for case in failures:
        types = case.findall("./properties/property[@name='og_call_type']")
        require(len(types) == 1 and types[0].get("value") in {"AssertionError", "Failed"},
                f"unconfirmed assertion: {xml}")
    return "KILLED"


def verify_evidence(directory, actual_exit):
    manifest = read(MANIFEST)
    for binding in [manifest["baseline"], *manifest["tests"].values(), manifest["mutants"]]:
        require(sha(ROOT / binding["path"]) == binding["sha256_bytes"], f"input changed: {binding['path']}")
    expected = set(manifest["expected_mutant_ids"])
    require(len(expected) == len(manifest["expected_mutant_ids"]) and expected, "invalid expected IDs")
    sides = {}
    for side in ("t0", "t1"):
        p = directory / f"preflight_{side}"
        outcome(Path(str(p) + "_junit.xml"), read(p.with_suffix(".json"))["exit_code"], True)
        statuses = {}
        for mid in sorted(expected):
            path = directory / "evidence" / f"{mid}_{side}"
            record = read(path / "result.json")
            statuses[mid] = outcome(path / "junit.xml", record["exit_code"])
            require(statuses[mid] == record["status"], f"status mismatch: {mid} {side}")
        sides[side] = {mid for mid, state in statuses.items() if state == "KILLED"}
    require({p.name for p in (directory / "evidence").iterdir()} ==
            {f"{mid}_{side}" for mid in expected for side in sides}, "unexpected evidence")
    k0,k1 = sides["t0"],sides["t1"]
    computed = dict(lost=sorted(k0-k1), gained=sorted(k1-k0), retained=sorted(k0&k1),
                    mutation_score={"t0":len(k0)/len(expected),"t1":len(k1)/len(expected)},
                    decision="REGRESSION" if k0-k1 else "NO_OBSERVED_REGRESSION" if k0 else "INCONCLUSIVE")
    report = read(directory/"verify_result.json")
    require(all(report.get(k) == v for k,v in computed.items()), "reported sets/score/decision mismatch")
    require(set(report["expected_mutant_ids"]) == expected, "report mutant IDs differ")
    require(actual_exit == report["exit_code"] == 1 and computed["lost"] == ["M012"],
            "S01 reference contract failed")
    return computed


def selfcheck(out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    temp = out/"tmp"
    temp.mkdir()
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    def run(name, args):
        argv = [sys.executable, *args]
        with (out/(name+".stdout")).open("wb") as stdout, (out/(name+".stderr")).open("wb") as stderr:
            code = subprocess.run(argv,cwd=ROOT,env=env,stdout=stdout,stderr=stderr).returncode
        (out/(name+".json")).write_text(json.dumps({"argv":argv,"exit_code":code},indent=2))
        return code
    try:
        bindings = read(ROOT/"tests/selfcheck_inputs.json")
        for path, digest in bindings.items():
            require(sha(ROOT/path) == digest, f"release input changed: {path}")
        require(run("tests",["-m","pytest","-q",*CORE_TEST_FILES,"--junitxml",str(out/"tests.xml")]) == 0,
                "frozen core regression suite failed")
        tests = ET.parse(out/"tests.xml").findall(".//testcase")
        require(len(tests) == EXPECTED_CORE_TEST_COUNT and all(t.find("skipped") is None for t in tests),
                "release test collection or execution incomplete")
        require(run("integrity",["-m","oracle_guard","check"]) == 0,"integrity failed")
        code = run("verify",["-m","oracle_guard","verify","--manifest",str(MANIFEST),"--out",str(out/"S01")])
        computed = verify_evidence(out/"S01",code)
        result = dict(
            status="VERIFIED",
            claims=["frozen core regression suite", "fixed input integrity", "S01 evidence agreement"],
            test_scope={
                "core_test_files": CORE_TEST_FILES,
                "core_test_count": EXPECTED_CORE_TEST_COUNT,
                "non_core_tests": (
                    "Agent M1/M2/Web, runtime preflight, release scope and eval manifest tests; "
                    "the full suite command runs every currently collected test."
                ),
                "full_suite_command": "python -m pytest -q tests",
            },
            S01=computed,
            cross_project_generalization="NOT_VERIFIED",
        )
    except (ValueError, KeyError, OSError, ET.ParseError) as exc:
        result = dict(status="NOT_VERIFIED", reason=str(exc))
    (out/"certificate.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    return 0 if result["status"] == "VERIFIED" else 2
