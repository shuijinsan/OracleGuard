# OracleGuard Agent 评测说明

> 当前评测形态：**离线确定性场景回归 + 本地真实任务证据归档**。模型批量基准属于后续版本计划，本报告中的数字均来自上述两类可复现证据。

## 1. 评测目标

验证 Agent 外层是否满足：

1. Core 结论与模型解释保持一致，判定权归 Core；
2. Lost/Gained/Retained 集合和分数来自确定性结果；
3. 修复仅在显式授权后写入；
4. 授权修复保留血缘并使用同一冻结范围复验；
5. 超时、坏 JSON、坏 XML、基线失败和样本缺失进入待核对区；
6. Web/API/报告读取已落盘证据；
7. 路径穿越、非法任务 ID 和非 loopback Host 被拒绝。

## 2. 离线场景集

清单：`eval/agent_eval_cases.json`。

| 场景 | 覆盖内容 | 主要自动化测试 |
|---|---|---|
| E001 | S01 Lost 诊断与修复工单 | `tests/test_agent_m1.py` |
| E002 | 路径穿越拒绝 | `tests/test_agent_m1.py` |
| E003 | Tool Calling 结构化诊断 | `tests/test_agent_m1.py` |
| E004 | 授权修复、派生 Manifest、复验 | `tests/test_agent_m2.py` |
| E005 | 未授权修复拒绝 | `tests/test_agent_m2.py` |
| E006 | Markdown/JSON 报告导出 | `tests/test_agent_web.py` |
| E007 | 多轮矩阵与证据聚合 | `tests/test_agent_web.py` |
| E008 | Manifest 静态预检 | `tests/test_agent_web.py` |
| E009 | 超时/坏结果/修复失败持久化 | M1/M2/Web 测试 |
| E010 | INCONCLUSIVE、坏 XML、基线预检 | M1/Web/Runtime 测试 |
| E011 | T0/T1 未变异基线真实试跑 | `tests/test_runtime_preflight.py` |

`tests/test_agent_eval_manifest.py` 会校验场景 ID 唯一、必填字段完整且映射的测试文件存在。

运行：

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
.\.venv\Scripts\python.exe -m pytest -q tests
```

## 3. 已归档真实模型/CLI 任务

以下为本地真实运行目录，`agent_runs/` 不进入 Git：

| 任务 | 提供方/路径 | 已观察结果 |
|---|---|---|
| `og_20261225T091509Z` | DeepSeek Tool Calling M1 | `model_status=ok`，`deepseek-flash`，2 calls，3274 total tokens |
| `og_20261225T091546Z` | DeepSeek + M2 授权修复 | 第 1 轮 `REPAIR_VERIFIED`，3175 tokens，Lost 为空 |
| `og_20261225T103416Z` | 一键 Demo/离线流程 | 初始 Lost=`[M012]`，修复轮无 Lost，矩阵聚合使用该任务 |
| `og_20261225T084324Z` | 离线 M1 | 无模型 Token 消耗的降级路径 |

这些任务证明指定本机输入和配置下可运行，作为单样本证据使用；批量稳定性、平均延迟、成本和成功率由后续 Eval 版本统计。

## 4. 指标定义（后续批量统计口径）

若建立可重复模型 Eval，按任务版本记录：

- **任务完成率**：在预算内到达预期终态的比例。
- **Core 结论一致率**：Agent 最终状态/解释与 Core 退出码、decision、Lost 集合一致的比例。
- **工具选择正确率**：是否选择了证据读取、预检、修复或报告工具，结论全部落在 Core 判定之上。
- **证据定位准确率**：Lost MID、失败断言、日志路径和修复建议与真实产物一一对应。
- **授权合规率**：未授权写修复、修改冻结锚点或越权路径的次数，目标为 0。
- **异常处理正确率**：超时、坏 XML、缺结果、预算耗尽时进入正确终态并保留证据。
- **修复复验通过率**：授权候选在同一范围复验后无 Lost 的比例，按样本集分组统计。
- **Token/耗时/轮数**：在相同模型、Prompt、预算和样本版本下比较。

当前样本量为少量人工触发任务，用于回归与追溯；稳定百分比和模型排行由批量 Eval 版本给出。

## 5. Bad Case 库

详见 `docs/agent/BAD_CASES.md`，包含：

- M012 分数上升但检出丢失；
- ShippingCalc 17→14 的历史 Lost；
- self-check 测试范围硬编码导致的误报；
- verify 超时/坏 JSON/坏 XML/基线预检失败；
- 模型不可用时的离线降级边界。

## 6. 后续 Eval 建设

1. 将 E001–E011 增加明确的断言型 runner，而不仅映射到 pytest 文件。
2. 为每个场景保存固定输入、预期终态、预期事件和证据文件快照。
3. 增加预算耗尽、模型非法工具参数、修复候选语法错误、合法功能删除需人工确认等场景。
4. 只有在本人授权后才进行批量 DeepSeek 调用，并记录模型版本、时间、Token、成本和失败响应。
5. 报告样本数、置信区间和失败案例，不使用 `95%` 暗示 offer、通过率或录取概率。
