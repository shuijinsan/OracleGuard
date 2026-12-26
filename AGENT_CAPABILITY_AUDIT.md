# OracleGuard Agent 工程能力审计

> 审计日期：2026-12-26  
> 审计基线：分支 `agent-mvp`，本地提交 `702a284`  
> 审计方式：源码静态核对、全量 pytest、Core self-check、依赖清单与历史运行文档交叉验证  
> 结论口径：**已实现 / 部分实现 / 未实现 / 待验证 / 待授权 / 执行受阻**。文档承诺不等于运行证据；历史模型调用不等于本轮重新调用。

## 0. 本轮基线证据

| 项目 | 命令或来源 | 实际结果 | 证据边界 |
|---|---|---|---|
| 全量测试 | `.venv\Scripts\python.exe -m pytest -q tests` | 退出码 0；测试收集与执行点数为 105 | 本机当前虚拟环境实测 |
| Core 自检 | `python -m oracle_guard self-check --out assurance/agent_upgrade_baseline_20261226` | `VERIFIED`；Core 测试范围 65 项；S01 `REGRESSION`，Lost=`M012`，T0=63.64%，T1=90.91% | `assurance/` 为本机证据目录，默认不提交 |
| 可选框架 | `importlib.util.find_spec` 检查 | `langgraph`、`mcp`、`fastapi`、`celery`、`redis`、`chromadb`、`sentence_transformers`、`rank_bm25`、`docker` 均未安装 | 不代表不能安装；新增依赖需锁定版本并补安装验证 |
| 历史真实模型 | `RESUME_EVIDENCE.md`、`PROJECT_STATE.md` | 历史记录显示 DeepSeek Tool Calling 真实联调与任务调用；本轮未调用付费模型 | 本轮无 Key 调用、无新增 Token 证据 |
| 浏览器回归 | `e2e/web_p2_walkthrough.py`、`UX_SKIP_RUN=1 e2e/ux_walkthrough.py` | 前一增量分别为 3/3 与 17/17 | 回放/合成任务与既有任务证据；不是本轮新 Core 子进程 |

## 1. 目标分层与现有代码映射

```text
用户交互层      dashboard_html.py + web.py 单页控制台
API 服务层      oracle_guard/agent/web.py（标准库 ThreadingHTTPServer）
Agent 编排层    agent_service.py 线性诊断状态机；repair_service.py 授权修复流程
知识与记忆层    未形成独立层；任务 JSON/JSONL 是任务状态，不是 RAG/长期记忆
工具调用层      diagnosis_agent.py 内置只读证据工具；guard_tools.py 适配 Core
核心验收层      compare.py / runner.py / integrity.py / preflight.py / verify_cmd.py
任务基础设施层  本地文件任务目录、子进程、超时；无队列/Worker/取消/断点续跑
评估可观测层    tests/、eval/ 历史样本、events.jsonl、报告导出；无统一 span/trace/轨迹评测
```

升级采用“绞杀者模式”：保留确定性 Core 与现有 CLI/报告契约，把现有函数包装为统一工具，再逐步把线性服务迁移到显式状态图；不一次性重写 Web、Core 和历史任务格式。

## 2. 30 项 Agent 工程能力审计

| # | 能力 | 状态 | 实际代码/证据位置 | 现有证据与缺口 | 业务适配度 | 升级方案 | 验收标准 |
|---:|---|---|---|---|---|---|---|
| 1 | LLM API 调用 | 部分实现 | `diagnosis_agent.py:109-165` `DeepSeekChatClient` | 已实现 OpenAI 兼容 `/chat/completions`、超时和 Key 缺失错误；历史有真实调用，本轮未复测 | 高 | 抽离模型 Provider、模型名、Prompt 版本、用量和错误分类 | 用 fake HTTP 客户端覆盖成功、鉴权、限流、超时、坏响应；授权后保留一次真实调用记录 |
| 2 | Prompt Engineering | 部分实现 | `diagnosis_agent.py` 内联系统提示与工具说明 | 能约束“证据优先”和输出结构；Prompt 未版本化、无独立模板与评测快照 | 高 | 新增 `agent/prompts/`，记录版本、变量、适用 Agent 和输出 Schema | 每个 Agent 有独立 Prompt 文件、版本号和离线样例回归 |
| 3 | Structured Output | 部分实现 | `diagnosis_agent.py:29-35` `DiagnosisSubmission`；`contracts.py` Pydantic 模型 | 最终诊断有模型结构和业务契约；工具参数与补丁输出尚未全部 Schema 化 | 高 | Supervisor/Repair/Reviewer 全部定义输入输出 Pydantic 模型 | 非法 JSON、缺字段、枚举越界均有确定性错误和重试/降级路径 |
| 4 | Function Calling | 已实现（窄口径） | `diagnosis_agent.py:132-165,308-373` | DeepSeek 原生 `tools`/`tool_calls` 循环；仅诊断证据工具 | 高 | 迁移到统一 Tool Registry，保留模型原生调用与离线结构化调用双适配 | 模型可发现工具、生成参数；参数错误不执行工具体并返回可恢复错误 |
| 5 | Tool Calling | 部分实现 | `diagnosis_agent.py:391+` `_dispatch_tool`；`guard_tools.py` | 可读取变异证据、Git 等；工具描述、权限、超时、Schema、重试和审计不统一 | 高 | 建立 `ToolDefinition`：名称、JSON Schema、权限、超时、错误类型、是否写操作、审计事件 | 每个 P0 工具有 schema 测试、越权/坏参数测试和真实 Core 适配测试 |
| 6 | ReAct | 部分实现 | `diagnosis_agent.py:274-373` 模型→工具→观察→继续循环 | 存在有界工具循环，但未显式记录 Thought/Action/Observation，也无 ReAct 策略评测 | 中 | 在 trace 中标准化 `thought/action/observation/final`，不强制把所有流程做成 ReAct | 至少一条任务轨迹可展示工具选择依据、参数、结果和终止原因 |
| 7 | Planning | 部分实现 | `agent_service.py:116-227` 固定阶段；`web.py` 路由 | 当前是代码预定义流程，不是模型规划；能稳定执行但不会按缺口动态分解 | 高 | P0 增加 Supervisor 结构化下一步决策；P1 增加 Planner/VerificationPlan | 对“证据完整/待预检/有退化/待授权/预算耗尽”分别产生可验证路由 |
| 8 | Replanning | 未实现 | 无独立 replan 节点 | 修复失败后主要进入失败/预算状态，缺少基于反馈调整计划的显式闭环 | 高 | 把语法失败、Reviewer 意见、复验 Lost、超时映射为反馈事件并返回 Repair/Supervisor | 注入可恢复失败后，状态图进入对应重试分支且轮次/预算不重复计数错误 |
| 9 | Reflection | 部分实现 | `repair_service.py` 修复结果、轮次与日志；无 Reviewer Agent | 有客观复验反馈，但缺少独立语义审查和失败归因反思 | 高 | P0 新增 Reviewer Agent；确定性测试仍为最终门禁 | Reviewer 能输出范围、测试弱化、硬编码和副作用风险；审查不通过不得进入授权 |
| 10 | State Management | 部分实现 | `contracts.py:117-141` `TaskState`；`storage.py`；`agent_service.py` | 任务状态持久化到 JSON，状态枚举和更新时间完整；无统一图状态、检查点和迁移版本 | 高 | 新增 `AgentState` 与状态图 Checkpointer；保留旧 `task.json` 兼容导出 | 图状态字段均有生产者、持久化、消费者和执行前校验；旧任务详情仍可打开 |
| 11 | Context Management | 部分实现 | `diagnosis_agent.py:375-389` `_compact_evidence`；`guard_tools.py:46-49` 截断 | 有证据截断和字段压缩；无按 Agent 角色组装、来源优先级和上下文预算 | 中 | 为 Supervisor/Repair/Reviewer 分别构建最小上下文，记录截断与来源 | 测试证明密钥/超长日志不撑爆上下文，且关键 MID、路径、哈希不丢失 |
| 12 | Multi-Agent | 未实现 | 当前只有一个诊断模型客户端和确定性修复服务 | 无 Supervisor/Repair/Reviewer 分工、消息协议或独立 Prompt/权限 | 高 | P0 实现三个逻辑 Agent；可用同一模型客户端和不同 Schema，不引入不必要进程拆分 | 至少离线 fake 模型与授权后真实模型各完成一条协作轨迹；记录分工和成本 |
| 13 | RAG | 未实现 | 无 `rag/`、索引或检索依赖 | README、报告、历史 JSON 可作为语料，但尚未分块、索引、检索或引用 | 中高 | P1 建立本地文档/案例分块、关键词+向量混合检索和来源字段 | Recall@K/MRR 评测；检索结果可追溯到文件版本与证据状态 |
| 14 | Vector Search | 未实现 | 未安装 Chroma/sentence-transformers | 无 Embedding、向量库或索引重建流程 | 中 | 数据量小时优先可插拔本地向量后端；避免把向量库作为 P0 硬依赖 | 相同语料可重建索引；过滤 project/version/knowledge_type；返回来源 |
| 15 | Short-term Memory | 部分实现 | `task.json`、`events.jsonl`、`diagnosis.json`、修复轮目录 | 可查看历史任务和事件；服务重启后不能从图节点自动续跑 | 高 | P1 使用 SQLite Checkpointer/任务事件恢复；先支持可恢复节点和幂等键 | 模拟进程重启后可查询状态并从安全边界恢复，不重复应用已授权补丁 |
| 16 | Long-term Memory | 未实现 | 无 `memory/` 模块 | 历史案例以文件存在，但没有跨任务记忆写入、去重、失效和命名空间 | 中高 | 仅把复验通过/失败且有证据的案例写入长期记忆，模型假设单独标记 | 任务 A 产生经验，任务 B 可按项目和版本检索；无证据内容不得写成已验证事实 |
| 17 | Human-in-the-loop | 已实现（修复授权） | `repair_service.py:31-42,183+`；Web 授权复选框/授权人/说明 | 授权记录、轮次预算、派生 Manifest 和同范围复验已落地；补丁哈希/版本绑定仍需加强 | 高 | 授权绑定 patch hash、目标文件哈希、轮次、有效期和允许动作；迟到/变更授权失效 | 未授权、拒绝、参数变更、补丁变更、重复提交均不执行写修复工具 |
| 18 | MCP | 未实现 | 无 `mcp_server/`，未安装 `mcp` | 现有能力只能通过 Python/Web/CLI 使用，外部 Coding Agent 不能标准发现工具 | 高（求职展示） | P0/P1 间增加官方 Python MCP SDK 的 stdio Server，先暴露只读验收/报告工具，修复仍走授权 | 真实 MCP Client 完成 initialize、tools/list、tools/call、异常和关闭 |
| 19 | A2A | 未实现 | 无独立 Agent 服务协议层 | 任务书将其列为 P2；当前没有可验证 A2A 端点或外部 Agent 协作 | 低（当前阶段） | MCP 与任务 API 稳定后再封装独立质量验收服务 | 以真实协议消息和外部客户端任务委托为验收，不写概念性 README 冒充 |
| 20 | Agent Eval | 部分实现 | `eval/agent_eval_cases.json`、`tests/`、S01/ShippingCalc 历史实验 | 有确定性 Core 测试和离线案例；缺少工具选择、轨迹、Token、修复成功率和对照实验 | 高 | 新增 `evaluation/` 四层指标与可复现 runner；开发集/留出集分离 | 每条 Eval 有输入、预期路由、工具断言、最终 Core 结果和报告；不把 LLM 评分当最终事实 |
| 21 | Tracing | 部分实现 | `storage.py:30-35` `append_event`；`agent_service.py` 各阶段事件；Web 时间线 | 有业务事件，无 trace_id/span_id/父子关系/模型调用与工具耗时统一 schema | 高 | 新增 `tracing/`，把节点、Agent、工具、模型、审批和错误写成 span | 一次任务可还原父子调用、耗时、Token、参数摘要和脱敏结果 |
| 22 | 异步任务队列 | 未实现 | `web.py:445+` ThreadingHTTPServer；前端单全局 busy | 请求同步执行；无线程池任务持久化、取消、Worker、重试、幂等或多 Worker | 高（真实体验） | P1 先做单机 JobRunner + SQLite/文件状态；Redis/Celery 作为第二阶段 | 后台提交、状态查询、失败重试、超时和并发隔离有真实测试；取消需能终止受控子进程 |
| 23 | 代码生成 | 未实现（动态补丁） | 当前修复来自 `fixtures/repairs/*.py` 人工候选 | 不能由 Repair Agent 现场生成 unified diff；历史结果不能证明 LLM 自动修复 | 高 | P0 增加补丁生成模型适配、Prompt、Schema、diff 解析和离线 fake patch；真实调用待授权 | 离线测试证明生成→解析→范围校验；真实模型实验单独标记模型/版本/Token |
| 24 | 补丁应用 | 部分实现 | `repair_service.py:86-145,183+` 复制候选、diff、派生 Manifest、Core 复验 | 支持受控候选文件替换和血缘记录；不是通用 `git apply`，缺少补丁冲突/哈希强绑定和独立工作区 | 高 | 增加 patch validator、原始 blob 哈希、独立 worktree/临时目录和语法检查 | 越界文件、上下文冲突、版本不一致、语法错误均在执行测试前拒绝且不污染基线 |
| 25 | 隔离执行 | 部分实现 | `guard_tools.py:35-43,52+` 路径限制、子进程、超时；任务独立目录 | 有路径边界、超时和任务目录；无容器、CPU/内存限制、网络策略和进程树清理证明 | 高 | P0 使用临时工作区+最小环境+进程超时；开放通用执行前补容器/资源限制 | 路径穿越、符号链接、超时进程、越权写和敏感环境变量有负向测试 |
| 26 | 自动化测试 | 已实现 | `tests/` 共 105 项；`e2e/ux_walkthrough.py`、`e2e/web_p2_walkthrough.py` | 覆盖 Core、Agent、Web、修复服务和浏览器主路径；未覆盖 LangGraph/MCP/RAG/记忆新模块 | 高 | 新模块按单元/集成/Agent 轨迹/安全/E2E 分层补测 | 每个 P0 模块先有可区分旧行为的失败/成功测试，全量回归通过 |
| 27 | 工程部署 | 部分实现 | `pyproject.toml`、CLI entry points、`.github/workflows/ci.yml`、README/START_HERE | 本地可安装运行；CI 未远程验证，无 Docker Compose、发布 Release 或公网部署 | 中 | P1 补可复现安装、Docker/Compose 与数据卷；推送/发布需另行授权 | 干净虚拟环境或容器按文档启动；健康检查和示例任务可复现 |
| 28 | 网页专业轨迹 | 部分实现 | `dashboard_html.py` 五入口、事件时间线、修复轮、报告下载 | 非技术结果页完整；缺少 LangGraph 图、Agent 分工、RAG/记忆/MCP/Eval 专业视图 | 中高 | API 提供 trace/eval/knowledge 数据后增量增加“专业视图”，不破坏默认业务页 | 普通视图无技术术语堆砌；专业视图可定位节点、工具、补丁、审查和 Token |
| 29 | 安全与密钥治理 | 部分实现 | `web.py` loopback/Host 校验；`.gitignore`；路径校验；授权记录 | 已覆盖本地 Web 常见风险和 Key 不入库；缺少 Prompt Injection、资源限制、审计脱敏和补丁签名级授权测试 | 高 | 新增 `security/` 测试与审计日志；外部仓库内容统一标记为不可信数据 | 合成密钥不进入事件/报告；注入文本不能提升工具权限或绕过审批 |
| 30 | 学习与面试材料 | 部分实现 | `RESUME_EVIDENCE.md`、`AGENT_DESIGN.md`、`PROJECT_STATE.md`、`TASKS.md` | 有真实证据和面试讲法；未按任务书形成 LangGraph/RAG/MCP 等系统学习手册和个人闭卷任务 | 中（求职目标） | 新增 `AGENT_LEARNING.md`、`INTERVIEW_GUIDE.md`，区分本人完成/AI 辅助/历史成果 | 每个知识点有代码位置、运行证据、面试题和本人动手任务；不把助手编码记为本人 PASS |

## 3. P0 能力闭合顺序

1. **统一工具层与 Trace 骨架**：先包装现有只读/验收/报告工具，统一 Schema、权限、超时和事件。
2. **LangGraph 状态与 Supervisor 路由**：用显式状态图替换隐式分支判断，保留旧服务 API。
3. **Repair/Reviewer 与补丁门禁**：先支持结构化补丁对象和离线 fake 模型，再接真实模型。
4. **授权应用与同范围复验**：补丁哈希、文件哈希、独立目录、Reviewer 结论、Core 结果全部落盘。
5. **MCP Server 与基础 Eval**：暴露只读工具，使用真实 MCP Client 验证；建立任务级轨迹评测。
6. **网页轨迹与文档证据**：展示图节点、Agent 分工、工具调用、审查、补丁和 Eval 结果。

P1 再进入 RAG、长期记忆、SQLite 恢复、异步 Worker、FastAPI/SSE、Docker 和完整 Eval 对照实验；P2 再进入 A2A、分布式队列和多模型路由。

## 4. 历史实验与本轮实验登记

### 4.1 历史已验证材料（来源记录，非本轮重跑）

- Core 初始发布自检：44 项完整性检查、65 项 Core 测试；S01 `63.64%→90.91%`，Lost=`[M012]`。
- Agent M1/M2：历史真实任务覆盖诊断、DeepSeek Tool Calling、授权修复和修复复验；任务 ID 与产物位于 `agent_runs/`。
- Web UX：`og_20261225T142554Z` 曾完成授权修复后 `REPAIR_VERIFIED`；E2E 17/17。
- 2026-12-26 Web 增量：Manifest 上传、修复候选、失败重试；聚焦浏览器回归 3/3，回放 E2E 17/17，全量测试 105 项。

### 4.2 本轮升级实验

| 实验 ID | 日期 | 类型 | 输入 | 结果 | 状态 |
|---|---|---|---|---|---|
| `BASELINE-20261226-PYTEST` | 2026-12-26 | 本机自动化测试 | `pytest -q tests` | 退出码 0，105 个测试点全部通过 | 已验证 |
| `BASELINE-20261226-SELFCHECK` | 2026-12-26 | Core 自检 | `oracle_guard self-check` | `VERIFIED`；S01 指标与历史一致 | 已验证 |
| `AGENT-UPG-LLM-*` | 未执行 | 付费模型 | 无 | 未发起新模型调用 | 待授权/待验证 |
| `AGENT-UPG-LANGGRAPH-*` | 未执行 | 新框架集成 | 依赖未安装 | 架构设计中 | 执行受阻于依赖版本确认与安装 |
| `AGENT-UPG-MCP-*` | 未执行 | 协议集成 | MCP SDK 未安装 | 未开始 | 待实现 |

## 5. 不能直接宣称的结果

- 不能宣称已使用 LangGraph、多 Agent、RAG、长期记忆、MCP、A2A、Celery 或 Docker：当前依赖和代码均未闭合。
- 不能宣称 LLM 已动态生成并验证修复补丁：现有修复候选是人工预置文件。
- 不能宣称任务可取消、断点续跑或多 Worker：当前是本地同步子进程和文件状态。
- 不能把历史 DeepSeek 调用表述为本轮升级后的多 Agent 协作结果。
- 不能把 AI 辅助编码记为学员本人闭卷实现；个人能力等级仍需本人无提示实现和运行证据。
