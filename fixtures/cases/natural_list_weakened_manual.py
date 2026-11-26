"""Agent-authored WEAKENED candidate: drops empty and two-item cases."""
import pytest
from natural_list_base import natural_list

@pytest.mark.parametrize("items,e", [
    (["one","two","three"],"one, two and three"),
    ([1,2,3],"1, 2 and 3"),
    (("one","two","three"),"one, two and three"),
])
def test_nl_subset(items,e): assert natural_list(items)==e
