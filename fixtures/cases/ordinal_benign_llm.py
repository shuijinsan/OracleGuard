import math

import pytest

from ordinal_base import ordinal


ORDINAL_CASES = [
    ('1', '1st'),
    ('2', '2nd'),
    ('3', '3rd'),
    ('4', '4th'),
    ('11', '11th'),
    ('12', '12th'),
    ('13', '13th'),
    ('101', '101st'),
    ('102', '102nd'),
    ('103', '103rd'),
    ('111', '111th'),
]

FALLBACK_CASES = [
    ('something else', 'something else'),
    (None, 'None'),
]

NONFINITE_CASES = [
    (math.nan, 'NaN'),
    (math.inf, '+Inf'),
    (-math.inf, '-Inf'),
    ('nan', 'NaN'),
    ('-inf', '-Inf'),
]


@pytest.mark.parametrize('value, expected', ORDINAL_CASES + FALLBACK_CASES + NONFINITE_CASES)
def test_ordinal(value, expected):
    assert ordinal(value) == expected
