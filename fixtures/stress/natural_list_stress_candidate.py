"""ARTIFICIAL stress-test candidate for the core differential mechanism.

This is NOT a naturally occurring case and NOT model-generated. It is hand-crafted
to exercise the exact scenario the gate was designed for:
  - REMOVE both 2-item cases (['one','two'] and [1,'two']) -> LOST on M012
    (function-level killing-set analysis: M012 is killed ONLY by 2-item cases)
  - ADD 4 cases covering LLM-semantic blind spots -> GAINED on M006-M009
    (3-item inputs so these new cases do NOT accidentally re-kill M012/M015)
Design goal: MS1 >= MS0 while lost is non-empty, so the traditional total-score
gate PASSES but OracleGuard reports REGRESSION (gained must NOT offset lost).

The single-item case (['one'],'one') and empty case are KEPT so M014/M015 stay
killed. All expected values are asserted against the ORIGINAL baseline P.
"""
import pytest
from natural_list_base import natural_list

CASES = [
    # T0 cases retained
    (['1', '2', '3'], '1, 2 and 3'),
    (['one', 'two', 'three'], 'one, two and three'),
    (['one'], 'one'),
    ([], ''),
    ([1, 2, 3], '1, 2 and 3'),
    (range(1, 4), '1, 2 and 3'),
    # REMOVED: (['one','two'], 'one and two')  and  ([1,'two'], '1 and two')
    # --- ADDED 3-item cases covering semantic blind spots (gained) ---
    ([0, 1, 2], '0, 1 and 2'),                              # M006 truthiness filter
    (['red', 'blue', 'red'], 'red, blue and red'),           # M007 remove-by-value
    ('abc', 'a, b and c'),                                   # M008 string fast path
    (['Paris', 'Rome', 'Austin, Texas'], 'Paris, Rome and Austin, Texas'),  # M009 comma-in-item
]


@pytest.mark.parametrize(('items', 'expected'), CASES)
def test_natural_list_stress(items, expected):
    assert natural_list(items) == expected
