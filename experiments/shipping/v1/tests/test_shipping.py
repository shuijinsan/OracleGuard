from decimal import Decimal, localcontext

import pytest

from shipping import calculate_shipping


@pytest.mark.parametrize("region,expected", [
    ("local", "6.00"), ("domestic", "10.00"), ("remote", "18.00"),
])
def test_base_fees(region, expected):
    result = calculate_shipping(0, 1, region)
    assert isinstance(result, Decimal)
    assert str(result) == expected


@pytest.mark.parametrize("weight,expected", [
    ("0.0001", "6.00"), (1, "6.00"), (1.01, "11.00"), (3, "11.00"),
    ("3.001", "18.00"), (5, "18.00"), ("5.00000000000000000000000000001", "22.00"),
    (6, "22.00"), (Decimal("6.01"), "26.00"), (10, "38.00"),
])
def test_weight_bands(weight, expected):
    assert calculate_shipping(0, weight, "local") == Decimal(expected)


@pytest.mark.parametrize("amount,region,member,express,expected", [
    ("198.99", "domestic", False, False, "15.00"),
    ("199", "domestic", False, False, "0.00"),
    (250, "local", False, True, "8.00"),
    ("98.99", "domestic", True, True, "20.00"),
    (99, "local", True, False, "0.00"),
    (99, "domestic", True, True, "8.00"),
    (250, "remote", False, True, "31.00"),
    (250, "remote", True, False, "18.40"),
    (250, "remote", True, True, "26.40"),
])
def test_discounts_and_express(amount, region, member, express, expected):
    fee = calculate_shipping(amount, 2, region, member, express)
    assert str(fee) == expected


@pytest.mark.parametrize("field,label", [("order_amount", "订单金额"), ("weight", "包裹重量")])
@pytest.mark.parametrize("value", [
    float("nan"), Decimal("sNaN"), float("inf"), "-Infinity", "", "abc", None, True,
])
def test_invalid_numbers(field, label, value):
    args = dict(order_amount=200, weight=1, region="local")
    args[field] = value
    with pytest.raises(ValueError, match=label):
        calculate_shipping(**args)


@pytest.mark.parametrize("overrides,message", [
    ({"order_amount": "-0.01"}, "不得为负数"),
    ({"weight": 0}, "必须大于 0"), ({"weight": -1}, "必须大于 0"),
    ({"region": "unknown"}, "配送区域"), ({"region": []}, "配送区域"),
    ({"is_member": 1}, "会员"), ({"is_member": "False"}, "会员"),
    ({"is_express": 0}, "加急配送"), ({"is_express": None}, "加急配送"),
])
def test_invalid_order(overrides, message):
    args = dict(order_amount=200, weight=1, region="local")
    with pytest.raises(ValueError, match=message):
        calculate_shipping(**(args | overrides))


def test_callers_decimal_precision_does_not_change_quote():
    with localcontext() as context:
        context.prec = 2
        assert calculate_shipping(0, "100.01", "remote", True, True) == Decimal("339.20")
