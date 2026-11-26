import subprocess
import sys
from pathlib import Path

import pytest


ENTRY = Path(__file__).resolve().parents[1] / "main.py"


def run_cli(answers):
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(ENTRY)],
        input=answers, encoding="utf-8", capture_output=True, check=True, timeout=10,
    ).stdout


def test_field_retries_and_two_consecutive_quotes():
    output = run_cli("abc\n99\n0\n5.1\nunknown\n Remote \n?\nY\n是\ny\n199\n1\nlocal\n否\nn\nn\n")
    for message in ("订单金额必须是有限数值", "包裹重量必须大于 0", "配送区域必须是", "请输入 y、n"):
        assert message in output
    quotes = [line.split("最终运费：")[1] for line in output.splitlines() if "最终运费：" in line]
    assert quotes == ["35.20 元", "0.00 元"]
    assert output.rstrip().endswith("已退出。")


@pytest.mark.parametrize("answers", ["", "99\n", "99\n1\nlocal\nQ\n"])
def test_exit_mid_order(answers):
    output = run_cli(answers)
    assert "最终运费：" not in output
    assert output.rstrip().endswith("已退出。")
