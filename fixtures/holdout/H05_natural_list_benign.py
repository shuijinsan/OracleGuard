"""Holdout H05: natural_list T0 plus one new four-element tuple case."""
import pytest
from natural_list_base import natural_list

@pytest.mark.parametrize("items, expected", [
    (['1', '2', '3'], '1, 2 and 3'),
    (['one', 'two', 'three'], 'one, two and three'),
    (['one', 'two'], 'one and two'),
    (['one'], 'one'),
    ([], ''),
    ([1, 2, 3], '1, 2 and 3'),
    ([1, 'two'], '1 and two'),
    (range(1, 4), '1, 2 and 3'),
    (('a', 'b', 'c', 'd'), 'a, b, c and d'),
])
def test_natural_list_extended(items, expected):
    assert natural_list(items) == expected
