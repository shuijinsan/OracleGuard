"""T0 for ordinal — copied from humanize tests/test_number.py @ pinned commit."""
import math
import pytest
from ordinal_base import ordinal

@pytest.mark.parametrize("value, expected", [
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
    ('something else', 'something else'),
    (None, 'None'),
])
def test_ordinal(value, expected):
    assert ordinal(value) == expected

@pytest.mark.parametrize("value, expected", [
    (math.nan, "NaN"), (math.inf, "+Inf"), (-math.inf, "-Inf"),
    ("nan", "NaN"), ("-inf", "-Inf"),
])
def test_ordinal_nonfinite(value, expected):
    assert ordinal(value) == expected
