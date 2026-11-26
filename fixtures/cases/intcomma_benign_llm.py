import math

import pytest

from intcomma_base import intcomma


INTEGER_CASES = [
    (100, '100'),
    (1000, '1,000'),
    (10123, '10,123'),
    (10311, '10,311'),
    (1000000, '1,000,000'),
]

TEXT_INTEGER_CASES = [(str(value), expected) for value, expected in INTEGER_CASES]

OTHER_CASES = [
    (1234567.25, '1,234,567.25'),
    ('1234567.1234567', '1,234,567.1234567'),
    (None, 'None'),
    (14308.4, '14,308.4'),
    (1234.5454545, '1,234.5454545'),
]

NONFINITE_CASES = [
    (math.nan, 'NaN'),
    (math.inf, '+Inf'),
    (-math.inf, '-Inf'),
    ('nan', 'NaN'),
    ('-inf', '-Inf'),
]


@pytest.mark.parametrize('value, expected', INTEGER_CASES + TEXT_INTEGER_CASES + OTHER_CASES + NONFINITE_CASES)
def test_intcomma(value, expected):
    assert intcomma(value) == expected
