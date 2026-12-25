# OracleGuard
**面向 AI 编程智能体的可复现、自审计式验收完整性验证工具**

程序和测试同时更新时，维护后的程序可以更正确，测试却可能漏掉过去能够发现的错误。OracleGuard 将两套测试放在同一个基准程序 P 上，逐项比较它们对冻结变异集 M 的检出能力。

| 实验 | 原分数 → 新分数 | 分数门禁 | OracleGuard |
|---|---|---|---|
| 人工压力样例 S01 | 7/11 → 10/11，63.6% → 90.9% | 放行 | 丢失 M012，新增 M006–M009 |
| 正常维护项目 ShippingCalc | 17/17 → 14/17 | 报警 | 定位 M14、M15、M17 |

ShippingCalc 两版自测分别为 48/48、42/42，核心行覆盖与分支覆盖均保持 100%。三项丢失分别涉及 None 金额、空字符串金额和空字符串重量。34 次原生 pytest 复核全部一致。此次分数门禁同样阻止验收；逐项比较提供了定位信息。新测试同时验证了旧实现对 Decimal 上下文的副作用。

## OracleGuard Agent 演示版

当前 `agent-mvp` 分支已提供本地 Agent 控制台、诊断/修复/复验 CLI 和一键 Demo。快速开始见 **[START_HERE.md](START_HERE.md)**。

```powershell
.\start_dashboard.bat
```

或运行完整命令行演示：

```powershell
.\run_demo.bat
```

Agent 只负责证据解释、工具编排、授权记录和修复流程；最终验收仍由确定性 Core 判定，不能修改冻结变异集、expected IDs、基准程序或 T0。

## 工作流程与架构

integrity 绑定清单与输入；runner 对 P 执行双套件预检，再按变异体和套件启动独立 pytest；compare 对照节点、失败性质和进程状态计算 lost、gained、retained。已证实的 lost 阻止验收。证据不完整或清单身份不一致时可能得到 INCONCLUSIVE。self-check 核对冻结契约、实际执行的测试和内置 S01 证据。

## 快速开始

在仓库根目录使用 CPython 3.13.14、pytest 8.3.4、coverage 7.6.10 执行：

```sh
python -m oracle_guard self-check --out results/runs/first-check
```

每次选用新的输出目录。成功自检包含 65 项测试、JUnit 和证书。S01 验证子进程的返回码 1 表示确认丢失。[完整复现说明](REPRODUCE.md)

## 仓库导航

核心源码在 oracle_guard/，测试和安全契约在 tests/。fixtures/、mutants/、evidence/ 提供冻结输入和离线回放。scripts/ 与 experiments/shipping/ 提供实验入口。research/ 按固定集、留出集、历史审计、发布自检和外部案例分类；docs/ 提供研究报告和许可说明。results/ 保留原生 CLI 所需的清单路径。

## 评估范围

12 个历史样例中，C 与 E 均检出 6 个削弱中的 4 个，在 4 个良性样例上均无误报，另有 2 个标签待复核。6 个留出样例中 F1–F5 的反例命中数均为 0。F2–F4 共享回放，因此结果反映同一回放条件下的差异，不归因于反馈机制。C02 提供了具体反例。v3.2 的 8/11 和 v3.3 的 11/11 来自不同测试协议。自检覆盖冻结输入上的既定安全契约。ShippingCalc 覆盖一个外部项目、一次维护与一组人工变异体。[安全边界](SECURITY.md) · [许可状态](LICENSE)
