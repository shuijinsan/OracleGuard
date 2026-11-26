"""ShippingCalc 的离线计费规则，金额单位为元，重量单位为 kg。"""

from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from math import ceil


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{label}必须是有限数值。")
    try:
        number = Decimal(str(value)) if isinstance(value, float) else Decimal(value)
    except (ValueError, InvalidOperation):
        raise ValueError(f"{label}必须是有限数值。") from None
    if not number.is_finite():
        raise ValueError(f"{label}必须是有限数值。")
    return number


def calculate_shipping(order_amount, weight, region, is_member=False, is_express=False):
    """返回保留两位小数的 Decimal 运费。非法参数引发 ValueError。"""
    amount = _number(order_amount, "订单金额")
    weight = _number(weight, "包裹重量")
    if amount < 0:
        raise ValueError("订单金额不得为负数。")
    if weight <= 0:
        raise ValueError("包裹重量必须大于 0。")
    base_fees = {"local": 6, "domestic": 10, "remote": 18}
    if not isinstance(region, str) or region not in base_fees:
        raise ValueError("配送区域必须是 local、domestic 或 remote。")
    for value, label in ((is_member, "会员"), (is_express, "加急配送")):
        if not isinstance(value, bool):
            raise ValueError(f"{label}参数必须为布尔值。")

    express = 8 if is_express else 0
    if region != "remote" and amount >= (99 if is_member else 199):
        return Decimal("8.00") if is_express else Decimal("0.00")

    if weight <= 1:
        surcharge = 0
    elif weight <= 3:
        surcharge = 5
    elif weight <= 5:
        surcharge = 12
    else:
        surcharge = 12 + (ceil(weight) - 5) * 4

    regular = Decimal(base_fees[region] + surcharge)
    with localcontext(Context(prec=max(28, regular.adjusted() + 5))):
        if is_member:
            regular *= Decimal("0.8")
        return (regular + express).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
