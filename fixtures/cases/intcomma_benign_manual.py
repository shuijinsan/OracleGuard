"""Agent-authored benign refactor: split integer/string/float groups."""
import math
import pytest
from intcomma_base import intcomma

@pytest.mark.parametrize("v,e", [(100,"100"),(1000,"1,000"),(10123,"10,123"),(10311,"10,311"),(1000000,"1,000,000")])
def test_ints(v,e): assert intcomma(v)==e

@pytest.mark.parametrize("v,e", [("100","100"),("1000","1,000"),("10123","10,123"),("1000000","1,000,000")])
def test_strs(v,e): assert intcomma(v)==e

@pytest.mark.parametrize("args,e", [((14308.40,),"14,308.4"),((14308.40,2),"14,308.40"),((1234.5454545,2),"1,234.55"),((None,),"None"),((math.nan,),"NaN"),((math.inf,),"+Inf"),((-math.inf,),"-Inf")])
def test_others(args,e):
    assert intcomma(*args)==e
