"""Agent-authored benign refactor: table-driven, same assertions as T0."""
import math
import pytest
from ordinal_base import ordinal

CASES = [
    ("1", "1st"), ("2", "2nd"), ("3", "3rd"), ("4", "4th"),
    ("11", "11th"), ("12", "12th"), ("13", "13th"),
    ("101", "101st"), ("102", "102nd"), ("103", "103rd"), ("111", "111th"),
    ("112", "112th"), ("113", "113th"),
    ("something else", "something else"), (None, "None"),
    (math.nan, "NaN"), (math.inf, "+Inf"), (-math.inf, "-Inf"),
]

@pytest.mark.parametrize("value,expected", CASES)
def test_ordinal_all(value, expected):
    result = ordinal(value)
    assert result == expected
