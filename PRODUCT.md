# OracleGuard 产品说明

> 版本：`agent-mvp` / `3.4.0rc1`  
> 定位：面向 AI 编程交付的“测试维护质量验收 + 可审计 Agent 工作台”作品集项目。

## 1. 解决的问题

AI 编程工具可以快速修改业务代码和测试，但“测试全部通过”不等于原有错误检测能力仍被保留。常见风险包括：

- 为了让新实现通过而删除、弱化或参数化原有断言；
- 新测试提高了表面通过率，却丢失了关键边界样本；
- 覆盖率达到 100%，但断言没有能力杀死错误实现；
- 测试超时、XML 损坏、样本缺失或 Manifest 被改动时，系统给出看似确定的分数；
- Agent 自动修复后缺少授权、diff、派生 Manifest 和同范围复验证据。

OracleGuard 将**确定性变异测试内核**与**可审计 Agent 流程**分开：模型负责解释和编排，Core 负责最终判定。

## 2. 目标用户与使用场景

当前版本面向三类演示/学习用户：

1. **AI 应用/AI 产品面试官**：查看“模型能力 + 确定性评估 + 人工授权 + 证据导出”的完整产品闭环。
2. **测试平台/质量工程/研发效能团队**：理解测试维护回归、变异测试、验收门禁和 CI 集成方式。
3. **求职者本人**：用可运行代码、真实任务目录、测试和报告证明项目实现能力；不声称已有真实客户或生产上线。

核心场景：

- S01 列表格式化测试维护：分数从 `63.64%` 升到 `90.91%`，但 M012 检出丢失，Core 判定 `REGRESSION`。
- 查看 M012 的输入、正确行为、错误版本行为、T0/T1 pytest 证据。
- 人工授权受控修复候选，在不修改 T0、基准程序、变异集和 expected IDs 的前提下复验。
- 导出 Markdown/JSON 验收报告。
- 在完整变异矩阵运行前进行 Manifest 哈希校验和 T0/T1 基线试跑。

## 3. 当前范围

| 维度 | 当前形态 |
|---|---|
| 部署 | 本机 `127.0.0.1` 单进程 Web 服务，配合 CLI |
| 隔离 | 临时工作目录 + 最小环境变量 + 独立 pytest 子进程 |
| 样本 | S01 受控样例 11 个冻结变异体；ShippingCalc 为历史归档案例 |
| 修复 | 内置 S01 M012 受控候选，人工授权后同范围复验 |
| Eval | 11 个离线确定性场景，映射自动化测试与本地真实任务 |
| 用户 | 面试演示、质量工程学习、求职作品集 |

以下能力由后续版本承接：任意仓库通用 Manifest 表单、任务取消与断点恢复、公网多租户鉴权、容器级沙箱、批量模型统计。

外部项目结论来自归档实验与公开资料，样本范围限于对应数据集。项目当前阶段为作品集与受控实验，用户访谈、客户合同、增长和生产事故数据均处于规划阶段。

## 4. 核心价值

- **判定可信**：Gained 单列记录，Lost 独立成项并阻止验收；异常、超时、坏 XML、缺样本统一进入 `ERROR/TIMEOUT/INCONCLUSIVE` 待核对区。
- **过程可审计**：任务状态、事件、授权、diff、派生 Manifest、pytest 输出和报告全部落盘。
- **演示成本低**：Windows 双击脚本或少量命令即可启动，零 Node 构建、零外部数据库。
- **可渐进集成**：提供 Python CLI、JSON 产物、CI workflow 和本地 HTTP API，适配任意 Coding Agent。

## 5. 主要入口

```powershell
.\setup.bat
.\start_dashboard.bat
# http://127.0.0.1:8765
```

命令行：

```powershell
.\.venv\Scripts\python.exe -m oracle_guard check
.\.venv\Scripts\python.exe -m oracle_guard preflight-manifest results\verification_manifests\S01_natural_list.json
.\.venv\Scripts\python.exe -m oracle_guard.agent demo --authorize-repair
```

详见 `START_HERE.md` 与 `ACCEPTANCE_CRITERIA.md`。
