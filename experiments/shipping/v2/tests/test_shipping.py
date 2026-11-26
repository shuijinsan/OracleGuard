from decimal import Decimal, Inexact, InvalidOperation, localcontext

import pytest

from shipping import calculate_shipping


@pytest.mark.parametrize(("region", "expected"), [
    ("local", "6.00"),
    ("domestic", "10.00"),
    ("remote", "18.00"),
])
def test_base_fee_and_return_contract(region, expected):
    fee = calculate_shipping(0, 1, region)
    assert isinstance(fee, Decimal)
    assert str(fee) == expected


@pytest.mark.parametrize(("weight", "expected"), [
    ("0.0001", "6.00"),
    (1, "6.00"),
    (1.01, "11.00"),
    (3, "11.00"),
    ("3.001", "18.00"),
    (5, "18.00"),
    ("5.00000000000000000000000000001", "22.00"),
    (6, "22.00"),
    (Decimal("6.01"), "26.00"),
    (10, "38.00"),
])
def test_local_weight_bands(weight, expected):
    assert calculate_shipping(0, weight, "local") == Decimal(expected)


@pytest.mark.parametrize(("member", "amount", "expected"), [
    (False, "198.99999999999999999999999999999", "15.00"),
    (False, 199, "0.00"),
    (True, "98.99999999999999999999999999999", "12.00"),
    (True, 99, "0.00"),
])
def test_domestic_free_shipping_threshold(member, amount, expected):
    assert str(calculate_shipping(amount, 2, "domestic", member)) == expected


@pytest.mark.parametrize(("region", "amount", "member", "express", "expected"), [
    ("local", 250, False, True, "8.00"),
    ("local", 99, True, True, "8.00"),
    ("domestic", 98, True, True, "20.00"),
    ("remote", 250, False, True, "31.00"),
    ("remote", 250, True, False, "18.40"),
    ("remote", 250, True, True, "26.40"),
])
def test_discount_and_express_combinations(region, amount, member, express, expected):
    assert str(calculate_shipping(amount, 2, region, member, express)) == expected


@pytest.mark.parametrize(("field", "value", "message"), [
    ("order_amount", "-0.01", "不得为负数"),
    ("order_amount", float("nan"), "订单金额必须是有限数值"),
    ("order_amount", "-Infinity", "订单金额必须是有限数值"),
    ("order_amount", True, "订单金额必须是有限数值"),
    ("order_amount", "abc", "订单金额必须是有限数值"),
    ("weight", 0, "必须大于 0"),
    ("weight", -1, "必须大于 0"),
    ("weight", Decimal("sNaN"), "包裹重量必须是有限数值"),
    ("weight", float("inf"), "包裹重量必须是有限数值"),
    ("weight", True, "包裹重量必须是有限数值"),
    ("weight", None, "包裹重量必须是有限数值"),
    ("region", "LOCAL", "配送区域"),
    ("region", [], "配送区域"),
    ("is_member", 1, "会员参数必须为布尔值"),
    ("is_member", "False", "会员参数必须为布尔值"),
    ("is_express", 0, "加急配送参数必须为布尔值"),
    ("is_express", None, "加急配送参数必须为布尔值"),
])
def test_invalid_field_even_when_order_would_ship_free(field, value, message):
    order = dict(order_amount=200, weight=1, region="local")
    order[field] = value
    with pytest.raises(ValueError, match=message):
        calculate_shipping(**order)


def test_exact_large_quote_under_low_caller_precision():
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        fee = calculate_shipping(0, "1e30", "remote", True, True)
        assert str(fee) == "3200000000000000000000000000016.00"


def test_invalid_input_preserves_caller_decimal_flags():
    with localcontext() as context:
        context.clear_flags()
        with pytest.raises(ValueError, match="订单金额"):
            calculate_shipping("abc", 1, "local")
        assert not context.flags[InvalidOperation]
