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

## 3. 产品边界

OracleGuard 不是：

- 通用安全沙箱；当前临时目录和最小环境变量不等于容器隔离。
- 通用任意仓库自动修复平台；当前内置 S01 受控样本和固定修复候选。
- 商业 SaaS；当前仅绑定 `127.0.0.1` 本地运行，未做公网部署、多租户或权限体系。
- 模型效果排行榜；未进行批量付费模型 Eval，不能报告模型命中率、offer 率或商业收益。

没有真实用户访谈、合同、增长数据或生产事故数据。文档中的外部项目结论来自归档实验和公开资料，样本范围仅限对应数据集。

## 4. 核心价值

- **判定可信**：Gained 不抵消 Lost；异常、超时、坏 XML、缺样本进入 `ERROR/TIMEOUT/INCONCLUSIVE`，不冒充 KILLED。
- **过程可审计**：任务状态、事件、授权、diff、派生 Manifest、pytest 输出和报告均落盘。
- **演示成本低**：Windows 双击脚本或少量命令即可启动，无需 Node 构建、Docker 或外部数据库。
- **可渐进集成**：提供 Python CLI、JSON 产物、CI workflow 和本地 HTTP API；不依赖特定 Coding Agent。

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
