# ShippingCalc 智能运费计算器

小型电商商家可在本地逐单估算运费。输入订单金额（元）、包裹重量（kg）、区域、会员身份与加急选项，程序显示两位小数的人民币运费。运行只需 Python 3.13 标准库。

## 运行

在本项目目录打开终端。以下命令使用已指向 Python 3.13 的 `python`。Windows 安装了 Python 启动器时，也可用 `py -3.13`。

```sh
python --version
python main.py
```

区域使用英文代码，命令行忽略大小写和首尾空格。是非题可输入 `y`、`n`、`是` 或 `否`。输错时只需重填当前字段，已填好的字段会保留。每次报价后可继续计算。任意提示处输入 `q` 即可退出。

## 计费规则

| 区域 | 基础运费 |
| --- | ---: |
| local（同城） | 6 元 |
| domestic（普通国内） | 10 元 |
| remote（偏远地区） | 18 元 |

| 包裹重量 w（kg） | 重量附加费 |
| --- | ---: |
| 0 < w ≤ 1 | 0 元 |
| 1 < w ≤ 3 | 5 元 |
| 3 < w ≤ 5 | 12 元 |
| w > 5 | 12 元，加上超出 5 kg 部分每公斤 4 元，超出部分向上取整 |

基础运费与重量附加费合为常规运费，会员按八折计。普通用户订单满 199 元、会员订单满 99 元时常规运费全免。偏远地区仍收常规运费，会员仍享八折。最后加收加急费 8 元，结果按四舍五入保留两位小数。

例如，会员订单 99 元、包裹 5.1 kg、选择加急，同城最终收 8.00 元。相同订单寄往偏远地区，最终收取 (18 + 12 + 4) × 0.8 + 8 = 35.20 元。

## 调用与校验

```python
from shipping import calculate_shipping

fee = calculate_shipping("99", "5.1", "remote", is_member=True, is_express=True)
print(fee)  # 35.20
```

`shipping.py` 提供独立的计费函数，返回 `Decimal`。金额和重量支持整数、浮点数、十进制字符串与 `Decimal`。精确小数可直接传字符串。金额必须非负，重量必须为正，两者必须有限。区域使用表中的小写代码，会员与加急参数只接受布尔值，默认均为 `False`。非法参数会引发带字段说明的 `ValueError`。

## 测试

在项目目录执行以下命令安装开发依赖并运行完整测试。

```sh
python -m pip install -r requirements.txt
python -m pytest -q
```

使用以下命令测量核心模块的语句与分支覆盖率：

```sh
python -m coverage run --branch --source=shipping -m pytest -q
python -m coverage report -m
```

`tests/test_shipping.py` 检查费率、重量进位、包邮门槛、优惠组合、非法输入以及调用方 Decimal 上下文的隔离。`tests/test_cli.py` 启动真实命令行进程，检查逐字段重试、连续报价和中途退出。维护前后的测试结果、本次覆盖率与交互记录见 [verification.txt](verification.txt)。

## 使用范围

本工具按上表对单个包裹计费。区域由使用者选择，报价不查询承运商实时费率。
