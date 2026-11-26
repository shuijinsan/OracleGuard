"""ShippingCalc 中文交互入口。"""

from shipping import calculate_shipping


def read_field(prompt):
    value = input(prompt).strip()
    if value.lower() == "q":
        raise EOFError
    return value


def read_yes_no(label):
    while True:
        value = read_field(f"{label}（y/n 或 是/否）：").lower()
        if value in ("y", "是"):
            return True
        if value in ("n", "否"):
            return False
        print("请输入 y、n、是或否。")


def main():
    print("ShippingCalc 智能运费计算器｜任意提示处输入 q 退出。")
    try:
        while True:
            amount = read_field("订单金额（元）：")
            weight = read_field("包裹重量（kg）：")
            region = read_field("区域（local 同城 / domestic 普通国内 / remote 偏远）：").lower()
            member = read_yes_no("是否为会员")
            express = read_yes_no("是否加急")
            try:
                fee = calculate_shipping(amount, weight, region, member, express)
            except ValueError as error:
                print(f"输入有误：{error} 请重新输入本单。")
                continue
            print(f"最终运费：{fee:.2f} 元")
            if not read_yes_no("继续计算"):
                break
    except (EOFError, KeyboardInterrupt):
        print()
    print("已退出。")


if __name__ == "__main__":
    main()
