"""Challenge the regression suite with each frozen single-fault edit."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def challenge(edit, out):
    case = out / edit["id"]
    case.mkdir()
    for name in ("oracle_guard", "tests", "fixtures", "mutants", "scripts"):
        shutil.copytree(ROOT/name, case/name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    src = case / edit["target"]
    text = src.read_text(encoding="utf-8")
    if text.count(edit["old"]) != 1:
        raise ValueError(f"fault context changed: {src}")
    src.write_text(text.replace(edit["old"], edit["new"]), encoding="utf-8")
    tmp = case/"tmp"
    tmp.mkdir()
    argv = [sys.executable, "-m", "pytest", "-q", "tests/test_assurance.py",
            "-k", "test_frozen_safety_contract", "--junitxml=suite.xml"]
    env = dict(os.environ,TMP=str(tmp),TEMP=str(tmp),PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               PYTHONDONTWRITEBYTECODE="1")
    with (case/"stdout.txt").open("wb") as stdout, (case/"stderr.txt").open("wb") as stderr:
        code = subprocess.run(argv,cwd=case,env=env,stdout=stdout,stderr=stderr,timeout=180).returncode
    doc = ET.parse(case/"suite.xml")
    tests = doc.findall(".//testcase")
    failures = [t.get("name") for t in tests if t.find("failure") is not None
                and (t.find("failure").get("message") or "").startswith(("assert ", "AssertionError:"))]
    expected = f"test_frozen_safety_contract[{edit['id']}-"
    killed = (code == 1 and len(tests) == 11 and not doc.findall(".//error")
              and any(name.startswith(expected) for name in failures))
    return dict(id=edit["id"],command=argv,exit_code=code,matching_failures=failures,
                mutant_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                status="KILLED" if killed else "SURVIVED" if code == 0 else "INCONCLUSIVE")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    out=parser.parse_args().out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    edits=json.loads((ROOT/"tests/faults.json").read_text())
    with ThreadPoolExecutor(3) as pool:
        results=list(pool.map(lambda edit:challenge(edit,out),edits))
    (out/"results.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print([(r["id"],r["status"]) for r in results])
    return 0 if all(r["status"]=="KILLED" for r in results) else 2


if __name__=="__main__":
    sys.exit(main())
