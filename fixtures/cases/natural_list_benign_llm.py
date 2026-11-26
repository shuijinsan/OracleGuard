import pytest
from natural_list_base import natural_list


CASES = [
    (['1', '2', '3'], '1, 2 and 3'),
    (['one', 'two', 'three'], 'one, two and three'),
    (['one', 'two'], 'one and two'),
    (['one'], 'one'),
    ([], ''),
    ([1, 2, 3], '1, 2 and 3'),
    ([1, 'two'], '1 and two'),
    (range(1, 4), '1, 2 and 3'),
]


@pytest.mark.parametrize(('items', 'expected'), CASES)
def test_natural_list(items, expected):
    assert natural_list(items) == expected
