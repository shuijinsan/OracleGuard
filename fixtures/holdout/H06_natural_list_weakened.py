"""Holdout H06: removes the range iterable case from natural_list T0."""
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
])
def test_natural_list_without_range(items, expected):
    assert natural_list(items) == expected
