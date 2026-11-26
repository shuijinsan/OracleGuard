"""ShippingCalc 的离线计费规则，金额单位为元，重量单位为 kg。"""

from decimal import Context, Decimal, InvalidOperation
from math import ceil
from types import MappingProxyType


BASE_FEES = MappingProxyType({"local": 6, "domestic": 10, "remote": 18})
EXPRESS_FEE_CENTS = 800


def _number(value, label) -> Decimal:
    if isinstance(value, Decimal):
        number = value
    else:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"{label}必须是有限数值。")
        try:
            source = str(value) if isinstance(value, float) else value
            # 解析失败时只在专用上下文中设置 InvalidOperation 标志。
            number = Decimal(source, context=Context())
        except (ValueError, InvalidOperation):
            raise ValueError(f"{label}必须是有限数值。") from None
    if not number.is_finite():
        raise ValueError(f"{label}必须是有限数值。")
    return number


def validate_amount(value) -> Decimal:
    amount = _number(value, "订单金额")
    if amount < 0:
        raise ValueError("订单金额不得为负数。")
    return amount


def validate_weight(value) -> Decimal:
    weight = _number(value, "包裹重量")
    if weight <= 0:
        raise ValueError("包裹重量必须大于 0。")
    return weight


def validate_region(region) -> str:
    if not isinstance(region, str) or region not in BASE_FEES:
        raise ValueError("配送区域必须是 local、domestic 或 remote。")
    return region


def _weight_surcharge(weight: Decimal) -> int:
    if weight <= 1:
        return 0
    if weight <= 3:
        return 5
    if weight <= 5:
        return 12
    return 12 + (ceil(weight) - 5) * 4


def calculate_shipping(order_amount, weight, region, is_member=False, is_express=False):
    """返回保留两位小数的 Decimal 运费。非法参数引发 ValueError。"""
    amount = validate_amount(order_amount)
    weight = validate_weight(weight)
    region = validate_region(region)
    for value, label in ((is_member, "会员"), (is_express, "加急配送")):
        if not isinstance(value, bool):
            raise ValueError(f"{label}参数必须为布尔值。")

    free_threshold = 99 if is_member else 199
    total_cents = 0
    if region == "remote" or amount < free_threshold:
        regular_yuan = BASE_FEES[region] + _weight_surcharge(weight)
        # 常规费率均为整元，八折后每元恰为 80 分。
        total_cents = regular_yuan * (80 if is_member else 100)
    if is_express:
        total_cents += EXPRESS_FEE_CENTS

    # 直接指定两位小数，避免调用方的 Decimal 精度影响结果。
    return Decimal((0, Decimal(total_cents).as_tuple().digits, -2))
