"""Authorized M2 repair candidate for the S01 OracleGuard demo.

This file restores the two binary-list assertions removed from the stress
candidate while retaining the four added semantic cases. It is a complete T1
candidate used by the repair service; the frozen baseline, T0 and mutant set
are not modified.
"""
import pytest
from natural_list_base import natural_list

CASES = [
    # T0 cases retained by the stress candidate
    (['1', '2', '3'], '1, 2 and 3'),
    (['one', 'two', 'three'], 'one, two and three'),
    (['one'], 'one'),
    ([], ''),
    ([1, 2, 3], '1, 2 and 3'),
    (range(1, 4), '1, 2 and 3'),
    # Restored binary-list coverage for M012
    (['one', 'two'], 'one and two'),
    ([1, 'two'], '1 and two'),
    # Added semantic cases retained from T1
    ([0, 1, 2], '0, 1 and 2'),
    (['red', 'blue', 'red'], 'red, blue and red'),
    ('abc', 'a, b and c'),
    (['Paris', 'Rome', 'Austin, Texas'], 'Paris, Rome and Austin, Texas'),
]


@pytest.mark.parametrize(('items', 'expected'), CASES)
def test_natural_list_stress(items, expected):
    assert natural_list(items) == expected
