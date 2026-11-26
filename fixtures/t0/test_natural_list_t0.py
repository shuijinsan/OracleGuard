"""T0 for natural_list — copied from humanize tests/test_lists.py @ pinned commit."""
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
])
def test_natural_list(items, expected):
    assert natural_list(items) == expected
