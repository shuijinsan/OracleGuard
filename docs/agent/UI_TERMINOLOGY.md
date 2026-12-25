# OracleGuard 用户界面术语映射表

生效日期：2026-12-25  
单一来源：`oracle_guard/agent/terminology.py`，接口：`GET /api/terminology`。

默认界面使用中文业务名称；英文状态码、字段名和 JSON 结构保留在“专业证据”、API、报告与日志中。后端判定逻辑和持久化状态码保持不变。

## 1. 配置与对象

| 英文/技术名称 | 默认中文名称 | 界面位置 |
|---|---|---|
| Manifest | 验收配置文件 | 创建任务、高级设置、任务证据 |
| Provider | 结果分析方式 | 创建任务表单 |
| Deterministic | 本地规则分析 | 分析方式下拉框 |
| DeepSeek | AI 智能分析 | 分析方式下拉框 |
| Maintenance Request | 本次代码修改目标 | 创建任务表单、任务详情 |
| Baseline / P | 统一比较使用的基准程序 | 技术详情、配置说明 |
| Mutant / M | 人为构造的错误版本 | 样本卡片、样本详情、技术证据 |
| T0 | 修改前的测试 | 指标、样本详情、轮次对比 |
| T1 | 修改后的测试 | 指标、样本详情、轮次对比 |
| Diff | 具体修改内容 | 修复预览、修复轮次 |
| stdout / stderr | 程序运行日志 | 专业证据、修复轮次 |
| JSON Evidence | 结构化技术证据 | 报告与专业证据区 |

## 2. 检查与执行操作

| 英文/技术名称 | 默认中文名称 | 说明 |
|---|---|---|
| Hash Check | 检查验收文件完整性 | 校验 Manifest 绑定文件哈希 |
| Runtime Preflight | 检查测试能否正常运行 | 在基准程序上试跑 T0/T1 |
| Diagnose / Verify | 执行质量验收 | 运行 Core 逐项变异比较 |
| Repair Authorization | 等待确认修复方案 | 展示候选、影响范围和 Diff 后等待授权 |
| Re-verification | 同范围复验 | 使用同一基准、T0 和冻结样本复跑 |

## 3. 样本结果与能力变化

| 状态码/指标 | 默认中文名称 | 业务含义 |
|---|---|---|
| KILLED | 成功发现错误 | 该错误版本被测试断言捕获 |
| SURVIVED | 错误通过测试 | 该错误版本未被测试捕获 |
| ERROR | 执行异常 | 样本执行过程出现测试或环境错误 |
| TIMEOUT | 执行超时 | 样本执行超过约定时间 |
| INCONCLUSIVE | 证据不足 | 当前日志或结果不足以形成确定判断 |
| Lost | 丢失项：原有检出能力丢失 | T0 能发现、T1 未发现 |
| Gained | 新增项：新增错误检出能力 | T0 未发现、T1 能发现 |
| Retained | 保留项：原有检出能力保留 | T0 与 T1 均能发现 |
| SURVIVED_BOTH | 新旧测试均漏检 | T0 与 T1 均未发现，作为共同覆盖缺口展示 |
| INVALID | 样本证据异常 | 样本结果、JUnit 或运行证据需要核对 |

## 4. 验收结论

| 状态码 | 默认中文结论 |
|---|---|
| REGRESSION | 发现质量退化 |
| NO_OBSERVED_REGRESSION | 当前验证范围内未观察到退化 |
| INCONCLUSIVE | 验收证据不足 |
| REPAIR_VERIFIED | 修复复验完成 |
| FAILED | 任务执行中断 |

已确认退化与证据不足同时存在时，页面分别展示“已确认丢失项”和“待补充证据”，两类证据不合并、不互相覆盖。

## 5. 任务状态与 Agent 事件

| 状态/事件 | 默认中文名称 |
|---|---|
| CREATED | 任务已创建 |
| COLLECTING_GIT | 读取代码上下文 |
| VERIFYING | 验收执行中 |
| ANALYZING_EVIDENCE | 分析验收证据 |
| AWAITING_REPAIR_AUTHORIZATION | 等待确认修复方案 |
| REPAIR_RUNNING | 修复复验执行中 |
| REPAIR_VERIFIED | 修复复验完成 |
| REPAIR_BUDGET_EXHAUSTED | 修复轮次已用完 |
| COMPLETED | 验收完成 |
| NEEDS_HUMAN | 需要人工核对证据 |
| FAILED | 任务执行中断 |
| task_created | 任务已创建 |
| git_context | 代码上下文已读取 |
| verify_completed | Core 验收执行完成 |
| verify_failed | 验收结果读取异常 |
| verify_timeout | 验收执行超时 |
| verify_inconclusive | 验收证据不足 |
| repair_started | 授权修复已开始 |
| repair_completed | 修复复验完成 |
| repair_failed | 修复轮执行中断 |

## 6. 修复候选来源

| 来源码 | 默认中文名称 | 当前真实性边界 |
|---|---|---|
| `builtin` | 人工预置修复候选 | 当前 S01 M012 修复来自仓库内冻结候选文件 |
| `ai_generated` | AI 生成修复建议 | 术语预留；自动补丁能力在后续版本接入 |
| `auto_generated` | 自动生成修复补丁 | 术语预留；当前不声称已实现 |

## 7. 历史教学数据口径

一分钟教学使用 S01 受控实验的历史归档结果：11 个冻结的人为构造错误版本中，T0 成功发现 7 个，原始 T1 成功发现 10 个；保留 6 项、新增 4 项、丢失 M012。错误版本用于检验测试有效性，并非业务代码中的真实线上缺陷。实时任务数据来自本次本机真实 Core 执行与授权修复复验。
