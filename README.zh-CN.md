# OracleGuard

**面向 AI 编程交付的测试维护质量验收与可审计 Agent 工作台**

程序和测试同时更新时，维护后的程序可能更正确，测试却可能漏掉过去能够发现的错误。OracleGuard 将新旧两套测试放在同一个基准程序上，逐项比较它们对冻结变异集的检出能力：**Gained 不抵消 Lost，证据不完整时输出 INCONCLUSIVE，而不是误判通过。**

> 当前仓库分支：`agent-mvp`；版本候选：`3.4.0rc1`。  
> 本项目是本地作品集和受控实验，不声称已有真实客户、生产上线、增长数据或商业收益。

## 1. 核心实验

| 实验 | 原分数 → 新分数 | 表面分数门禁 | OracleGuard 结论 |
|---|---|---|---|
| S01 人工压力样例 | 7/11 → 10/11，63.64% → 90.91% | 可能放行 | `REGRESSION`：Lost `[M012]`，Gained `[M006–M009]` |
| ShippingCalc 历史归档案例 | 17/17 → 14/17 | 报警 | 历史记录为 Lost `M14/M15/M17` |

ShippingCalc 归档材料显示：新旧原生测试分别 48/48、42/42 通过，行覆盖和分支覆盖均为 100%，34 次独立 pytest 复核一致。该案例来自 `research/shipping/` 与 `experiments/shipping/` 的历史实验，本轮 Agent 产品化未重新执行完整 ShippingCalc 矩阵，不能外推为普遍命中率或商业效果。

## 2. Agent MVP 能做什么

- 本地 Web 控制台：任务列表、诊断详情、变异矩阵、证据卡、修复轮次和报告下载。
- 诊断状态机：Git 只读上下文、Core verify、模型/离线解释、失败与 `INCONCLUSIVE` 状态落盘。
- 人工授权修复：授权人、diff、候选文件、派生 Manifest、同范围复验和修复轮日志。
- 执行前检查：
  - Manifest 路径、字节哈希、函数哈希和冻结绑定静态校验；
  - 未变异基线上 T0/T1 真实试跑。
- 异常证据链：verify/修复超时、结果 JSON 损坏、JUnit XML 错误、基线预检失败、缺失样本和 stderr 日志。
- 报告导出：从任务目录读取证据生成 Markdown/JSON，不重新计算 Core 判定。
- 离线 Eval 清单：`eval/agent_eval_cases.json` 映射 11 个确定性回归场景；这不是批量模型 benchmark。

## 3. 快速开始

Windows 双击：

```bat
setup.bat
start_dashboard.bat
```

浏览器打开：`http://127.0.0.1:8765`。

命令行一键演示：

```powershell
.\run_demo.bat
# 或
.\.venv\Scripts\python.exe -m oracle_guard.agent demo --authorize-repair
```

手动启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\oracleguard-agent.exe serve
```

开发验证环境为 Windows + Python 3.13.16 + pytest 8.3.4；`pyproject.toml` 声明 Python `>=3.10`。

## 4. 最终验收命令

在仓库根目录 PowerShell 执行：

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"

.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m oracle_guard check
.\.venv\Scripts\python.exe -m oracle_guard self-check --out assurance\final_selfcheck
```

本轮收口实际结果：

```text
全量测试：100 项通过（命令退出码 0）
完整性：INTEGRITY OK checked 44
Core 发布自检：VERIFIED，冻结 Core 65 项
S01：REGRESSION，lost=[M012]，gained=[M006,M007,M008,M009]
```

Core self-check 只运行 6 个冻结 Core 测试文件中的 65 项；Agent、Web、运行预检、发布范围和 Eval Manifest 测试由全量 `pytest tests` 执行。

Manifest 预检：

```powershell
.\.venv\Scripts\python.exe -m oracle_guard check-manifest results\verification_manifests\S01_natural_list.json
.\.venv\Scripts\python.exe -m oracle_guard preflight-manifest results\verification_manifests\S01_natural_list.json
```

S01 运行预检的已观察结果为 T0=8 tests、T1=10 tests，均无 failure/error。

## 5. 关键文档

- [START_HERE.md](START_HERE.md)：3 分钟演示路径。
- [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md)：最终验收清单。
- [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md)：本轮交付、验证结果和未完成项。
- [PRODUCT.md](PRODUCT.md) / [PRD.md](PRD.md) / [PRODUCT_DESIGN.md](PRODUCT_DESIGN.md)：产品定位、需求和交互设计。
- [SOLUTION_COMPARISON.md](SOLUTION_COMPARISON.md)：覆盖率、总分、变异测试和 Agent 方案对比。
- [AGENT_DESIGN.md](AGENT_DESIGN.md)：状态机、模块、授权、安全和后续工具接口。
- [AI_EVALUATION.md](AI_EVALUATION.md) / [eval/agent_eval_cases.json](eval/agent_eval_cases.json)：离线 Eval 与指标口径。
- [QUALITY_REPORT.md](QUALITY_REPORT.md)：内部评分和扣分原因。
- [RESUME_EVIDENCE.md](RESUME_EVIDENCE.md)：简历表达、面试讲法和证据映射。
- [docs/agent/BAD_CASES.md](docs/agent/BAD_CASES.md)：Bad Case 与异常样本库。
- [TASKS.md](TASKS.md)：任务台账；[PROJECT_STATE.md](PROJECT_STATE.md)：详细状态和真实任务 ID。

## 6. 安全与边界

- Web 服务监听本机 loopback，并对 Host 做白名单校验。
- 任务 ID、MID 和文件路径走白名单与目录边界检查。
- 修复走显式授权；baseline、T0、mutants、expected IDs 与 Core 比较规则由 Core 持有。
- `.env`、`agent_runs/`、`assurance/`、日志和本地虚拟环境由 `.gitignore` 排除。
- 执行隔离由临时目录、最小环境变量和子进程组成，适用于已审计的纯函数与测试。
- push、Release、公网部署和批量付费模型调用按授权流程执行。

## 7. 历史研究范围

12 个历史样例中，C 与 E 均检出 6 个削弱中的 4 个，在 4 个良性样例上均无误报，另有 2 个标签待复核。6 个留出样例中 F1–F5 的反例命中数均为 0。F2–F4 共享回放，因此结果反映同一回放条件下的差异，不归因于反馈机制。v3.2 的 8/11 和 v3.3 的 11/11 来自不同测试协议。详见 [REPRODUCE.md](REPRODUCE.md)、[SECURITY.md](SECURITY.md) 和 [LICENSE](LICENSE)。
