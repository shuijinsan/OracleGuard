"""Agent-authored benign refactor: grouped assertions, same behavior."""
import pytest
from natural_list_base import natural_list

@pytest.mark.parametrize("items,e", [
    (["1","2","3"],"1, 2 and 3"), (["one","two","three"],"one, two and three"),
    (["one","two"],"one and two"), (["one"],"one"), ([],""), ([""],""),
    ([1,2,3],"1, 2 and 3"), ([1,"two"],"1 and two"),
    (("one","two","three"),"one, two and three"), (range(1,4),"1, 2 and 3"),
])
def test_nl(items,e): assert natural_list(items)==e
