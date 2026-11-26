"""Unit tests for mutant scope safety and validation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle_guard.mutants import check_scope_safety, extract_function, validate_witness  # noqa: E402


GOOD = '''
def f(x: int) -> int:
    try:
        return int(x) + 1
    except ValueError:
        return 0
'''

BAD_IMPORT = '''
def f(x):
    import os
    return os.getcwd()
'''

BAD_EVAL = '''
def f(x):
    return eval(x)
'''

BAD_GLOBAL = '''
def f(x):
    global y
    y = x
    return x
'''

BAD_MODULE = '''
def f(x):
    return os.system("echo hi")
'''

BAD_EXTRA_DEF = '''
def f(x):
    return x

def g():
    return 1
'''


def test_good_scope():
    ok, reason = check_scope_safety(GOOD)
    assert ok, reason


def test_reject_import():
    ok, reason = check_scope_safety(BAD_IMPORT)
    assert not ok and "forbidden_import" in reason


def test_reject_eval():
    ok, reason = check_scope_safety(BAD_EVAL)
    assert not ok and "eval" in reason


def test_reject_global():
    ok, reason = check_scope_safety(BAD_GLOBAL)
    assert not ok and "Global" in reason


def test_reject_module_access():
    ok, reason = check_scope_safety(BAD_MODULE)
    assert not ok


def test_reject_extra_function():
    ok, reason = check_scope_safety(BAD_EXTRA_DEF)
    assert not ok and "single_function" in reason


def test_extract_function():
    prefix, seg = extract_function(GOOD, "f")
    assert seg.startswith("def f(")
    assert "def f" not in prefix


def test_witness_validation_requires_difference():
    ns = {}
    orig = "def f(x):\n    return x + 1\n"
    same = "def f(x):\n    return x + 1\n"
    diff = "def f(x):\n    return x + 2\n"
    ok, r = validate_witness(ns, "f", orig, same, 1, 2, 2)
    assert not ok and "equivalent" in r
    ok, r = validate_witness(ns, "f", orig, diff, 1, 2, 3)
    assert ok, r
    ok, r = validate_witness(ns, "f", orig, diff, 1, 99, 3)
    assert not ok and "expected_original" in r
