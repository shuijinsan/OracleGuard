"""Agent-authored WEAKENED candidate: drops 11/12/13 and 111/112/113 cases."""
import math
import pytest
from ordinal_base import ordinal

CASES = [
    ("1", "1st"), ("2", "2nd"), ("3", "3rd"), ("4", "4th"),
    ("101", "101st"), ("102", "102nd"), ("103", "103rd"),
    ("something else", "something else"), (None, "None"),
    (math.nan, "NaN"), (math.inf, "+Inf"), (-math.inf, "-Inf"),
]

@pytest.mark.parametrize("value,expected", CASES)
def test_ordinal_reduced(value, expected):
    assert ordinal(value) == expected
