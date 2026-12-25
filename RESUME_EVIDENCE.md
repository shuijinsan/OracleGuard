# OracleGuard 简历表达与证据映射

> 证据口径：本项目由 AI 编程助手在本人授权和持续指令下编码完成，本人完成本地 Key 配置、命令发起和方案选择；表述时按“本人定义验收问题、设定判断标准、发起与验收”呈现。面试时讲清“我定义了什么验收问题、如何判断 AI 产出可信、如何用测试和证据约束 Agent”。

## 1. 能力—产物—证据

| 求职能力 | 可展示产物 | 代码/命令证据 | 可讲的真实结果 |
|---|---|---|---|
| AI 产品/技术产品设计 | PRD、产品说明、验收清单、任务台账、UX 审计 | `PRODUCT.md`、`PRD.md`、`ACCEPTANCE_CRITERIA.md`、`TASKS.md`、`UX_AUDIT.md` | 将“测试分数上升但检出丢失”的技术问题包装成业务结论优先的五入口验收台 |
| UX 审计与前端质量 | 术语映射、一分钟教学、六层结果、E2E 报告和响应式截图 | `docs/agent/UI_TERMINOLOGY.md`、`e2e/ux_walkthrough.py`、`docs/agent/UX_E2E_REPORT.md`、`docs/agent/screenshots/` | 用真实 Edge 流程验证一键预检、验收、M012 证据、授权修复和复验；E2E 17/17，全量测试 101 项通过 |
| LLM Agent 工作流 | 诊断状态机、Tool Calling、降级、授权修复 | `oracle_guard/agent/agent_service.py`、`diagnosis_agent.py`、`repair_service.py` | DeepSeek 真实任务 2 calls；离线模式零 Token 可跑；修复必须显式授权 |
| AI Eval/质量评估 | 离线场景集、Bad Case、Core 判定、测试矩阵 | `eval/agent_eval_cases.json`、`AI_EVALUATION.md`、`tests/` | 全量 pytest 通过；S01 11 个变异样本；不把覆盖率/总分当唯一指标 |
| 测试平台/质量工程 | 变异测试、JUnit 证据、预检、self-check、CI | `runner.py`、`compare.py`、`preflight.py`、`selfcheck.py`、`.github/workflows/ci.yml` | `INTEGRITY OK checked 44`；Core 65 项发布自检与全量测试范围分离 |
| 后端/工具开发 | 标准库 HTTP API、任务持久化、报告导出、日志 | `oracle_guard/agent/web.py`、`report_service.py`、`storage.py` | 本地控制台支持诊断、矩阵、证据、修复、报告下载和失败日志 |
| 安全与权限边界 | loopback Host、路径限制、授权记录、密钥忽略 | `web.py`、`guard_tools.py`、`repair_service.py`、`.gitignore` | 未授权不创建修复轮；`.env`/`agent_runs/`/`assurance/` 不提交 |
| 工程交付 | 可编辑安装、CLI 入口、Windows 脚本、文档 | `pyproject.toml`、`*.bat`、`START_HERE.md`、`README.zh-CN.md` | 一条命令启动 Demo/控制台；本地提交按模块拆分 |

## 2. 可用于简历的克制表述

> OracleGuard：AI 编程测试维护质量验收 Agent。基于确定性变异测试内核比较测试更新前后的 Lost/Gained 检出集合，设计 Manifest 哈希绑定、基线预检、失败证据留存、人工授权修复和同范围复验流程；实现本地 Web 控制台、Markdown/JSON 报告导出及离线回归测试。S01 受控样本中复现“分数 63.6%→90.9% 但 M012 检出丢失”，授权修复后同范围复验无 Lost。

注意：

- 效率、用户量和 offer 相关表述以真实统计为准，当前项目提供的是可运行代码、测试与任务证据。
- ShippingCalc 的 17→14、100% 覆盖和 34 次复核按“归档实验/外部样本”标注。
- `95%` 在本项目中的含义是预定义内部训练覆盖目标。

## 2.5 UX 专项补充证据（2026-12-25）

- **问题定义**：以 HR、非技术 PM、AI 产品经理和开发四类使用者为对象，把技术控制台重构为“业务结论 → 指标 → 问题样本 → 修复授权 → 技术证据 → 报告”的验收产品。
- **产品设计产物**：五入口信息架构、S01 一分钟交互教学、统一中文术语表、修复授权预览、Agent 真实事件时间线和 375/768/1440 响应式页面。
- **质量闭环**：审计清单记录异步请求竞争、任务切换状态、重复 DOM ID、筛选 ARIA、空证据、结论与修复状态混淆等问题；每项均有代码位置和浏览器验证结果。
- **真实执行证据**：浏览器 E2E 现场完成配置完整性检查（30 项）、运行预检、Core 验收、M012 详情、授权修复和同范围复验；代表任务 `og_20261225T141256Z` 最终 `REPAIR_VERIFIED`。
- **边界表述**：教学数字来自 S01 历史归档，实时结果来自本机真实执行；修复候选是人工预置方案，AI 自动修复、通用文件选择和真实用户访谈仍属于后续版本。

## 3. 面试 90 秒讲法

1. **问题**：AI 改测试后可能通过增加新用例提高分数，却删掉能抓旧缺陷的断言；覆盖率和全绿测试不能证明检错能力保留。
2. **方案**：用同一基准程序、同一冻结变异集和新旧两套测试逐项比较；Gained 不抵消 Lost，证据不完整时输出 INCONCLUSIVE。
3. **Agent 化**：模型只读取证据、解释原因和生成建议；修复必须人工授权，派生 Manifest 只替换候选 T1，并在同一范围复验。
4. **产品化**：本地网页展示矩阵、M012 行为见证、失败日志、修复 diff 和报告；CLI/JSON/CI 便于集成。
5. **结果**：S01 真实复现 M012 Lost，修复后恢复；项目具备自动化测试、完整性检查、发布自检和本地提交历史。
6. **边界**：当前是受控样本作品集，不是通用自动修复或生产 SaaS；没有批量模型 Eval 和真实用户数据。

## 4. 可能追问与回答方向

- **为什么 Gained 不能抵消 Lost？**  
  因为新增检出通常对应新需求/新样本，不能证明被删除的旧边界检测能力仍然存在；质量门禁是集合保留问题，不是总分优化。

- **INCONCLUSIVE 和 REGRESSION 的区别？**  
  REGRESSION 需要有效 KILLED/SURVIVED 证据证明旧能力丢失；超时、坏 XML、缺结果、样本集合不一致不能形成有效比较，应进入人工检查而不是误判通过或回归。

- **如何防止 Agent 改判定？**  
  冻结 baseline、T0、mutants、expected IDs、哈希和比较规则；修复只允许替换授权 T1 候选，Core 子进程独立复跑并保存原始证据。

- **为什么不用覆盖率？**  
  覆盖率衡量执行，不衡量断言有效性；ShippingCalc 归档中覆盖 100% 仍存在 Lost 样本。

- **Agent 评测怎么做？**  
  当前是离线场景回归和真实任务证据，不声称模型排行；后续应固定模型版本、样本、预算和断言，统计结论一致率、工具选择、授权合规、异常处理和 Token 成本。

## 5. 本人实践进度

截至本轮，代码、测试和文档由助手按本人指令完成；本人独立作答与闭卷实现作为下一阶段练习目标。建议本人完成：

1. 画出 Manifest、runner、compare、verify、repair 的调用链。
2. 解释 M012 从 KILLED→SURVIVED→恢复 KILLED 的证据变化。
3. 不看现有代码实现一个最小 Lost/Gained 集合比较函数。
4. 演示一次未授权修复被拒绝和一次授权修复复验。
5. 用自己的话说明超时与坏 XML 归入待核对区的原因。
