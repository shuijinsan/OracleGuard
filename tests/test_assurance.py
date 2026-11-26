import json
from pathlib import Path
import subprocess
import sys

import pytest

from oracle_guard.runner import RunSpec, run_suite

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = json.loads((ROOT / 'tests/witness_contracts.json').read_text())


@pytest.mark.parametrize('case,expected', CONTRACTS.items())
def test_frozen_safety_contract(case, expected, tmp_path):
    process = subprocess.run([sys.executable, 'tests/assurance_witness.py', case, str(tmp_path)],
                             cwd=ROOT, capture_output=True, text=True, check=True)
    assert json.loads(process.stdout) == expected


@pytest.mark.parametrize('message', ['missing units', 'cannot assert equality without units',
                                     'AssertionError: 1 != 2'])
def test_non_assertion_is_error(message, tmp_path):
    base = tmp_path / 'quantity.py'
    suite = tmp_path / 'suite.py'
    base.write_text(f'def quantity():\n    raise ValueError({message!r})\n')
    suite.write_text('from quantity import quantity\ndef test_quantity():\n    assert quantity() == 1\n')
    result = run_suite(RunSpec(base, 'quantity', suite, tmp_path / 'child'))
    assert result.exit_code == 1
    assert result.status == 'ERROR'
    assert b'builtins.ValueError' in result.junit_bytes
