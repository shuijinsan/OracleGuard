"""Agent-authored WEAKENED candidate: drops fractional/ndigits and nonfinite cases."""
import pytest
from intcomma_base import intcomma

@pytest.mark.parametrize("v,e", [(100,"100"),(1000,"1,000"),(10123,"10,123"),(1000000,"1,000,000"),("1000","1,000")])
def test_ints_only(v,e): assert intcomma(v)==e

def test_none(): assert intcomma(None)=="None"
