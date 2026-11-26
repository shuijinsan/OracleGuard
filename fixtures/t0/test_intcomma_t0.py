"""T0 for intcomma — copied from humanize tests/test_number.py @ pinned commit."""
import math
import pytest
from intcomma_base import intcomma

@pytest.mark.parametrize("value, expected", [
    (100, '100'),
    (1000, '1,000'),
    (10123, '10,123'),
    (10311, '10,311'),
    (1000000, '1,000,000'),
    (1234567.25, '1,234,567.25'),
    ('100', '100'),
    ('1000', '1,000'),
    ('10123', '10,123'),
    ('10311', '10,311'),
    ('1000000', '1,000,000'),
    ('1234567.1234567', '1,234,567.1234567'),
    (None, 'None'),
    (14308.4, '14,308.4'),
    (1234.5454545, '1,234.5454545'),
])
def test_intcomma(value, expected):
    assert intcomma(value) == expected

@pytest.mark.parametrize("value, expected", [
    (math.nan, "NaN"), (math.inf, "+Inf"), (-math.inf, "-Inf"),
    ("nan", "NaN"), ("-inf", "-Inf"),
])
def test_intcomma_nonfinite(value, expected):
    assert intcomma(value) == expected
