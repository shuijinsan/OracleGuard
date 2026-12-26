# OracleGuard Agent 架构决策记录

> 日期：2026-12-26  
> 状态：已确认增量方向；依赖安装与真实模型调用待执行验证/授权  
> 关联文件：`AGENT_CAPABILITY_AUDIT.md`、`PROJECT_STATE.md`、`TASKS.md`

## ADR-001：确定性 Core 继续拥有最终验收权

**决策**：Lost/Gained/Retained、退出码、INCONCLUSIVE、Manifest 哈希、变异集和 expected IDs 仍由 OracleGuard Core 与现有文件契约决定。LLM、Reviewer 和 Agent 状态图不直接改写验收结论。

**理由**：AI 生成的解释和审查可能被测试日志、提示词注入或新增用例说服；集合比较、哈希校验和子进程复验可重复、可审计。

**后果**：Agent 层可以重组流程和生成候选补丁，但不能绕过 `verify_acceptance`、预检、授权和同范围复验。

## ADR-002：采用绞杀者模式，不重写现有 Core/Web

**决策**：新增 Agent 工程模块逐步包装现有 `agent_service.py`、`repair_service.py`、`guard_tools.py`、`matrix_service.py` 和报告服务；保留现有 CLI、HTTP JSON 字段、任务目录和 Web 页面兼容。

**目标模块**：

```text
oracle_guard/agent/
  graph/         # LangGraph StateGraph、节点、路由、checkpoint
  tools/         # 统一 Tool Registry、schema、权限、执行记录
  agents/        # Supervisor/Repair/Reviewer 角色 Prompt 与适配器
  patches/       # diff 校验、目标哈希、独立工作区、补丁应用
  tracing/       # trace/span 结构化记录
  evaluation/    # Agent 任务集、轨迹与指标
  rag/ memory/ mcp_server/ jobs/   # P1/P2 按需引入
```

**理由**：当前 105 项测试和真实任务证据是重要回归资产；整份重写会破坏历史任务、报告和 E2E。

## ADR-003：P0 引入 LangGraph 1.x 显式状态图

**已验证版本**：`langgraph==1.3.6`、`langgraph-checkpoint-sqlite==3.2.0` 已安装到项目 `.venv` 并写入 `pyproject.toml`；A004 状态图、审批恢复和 SQLite checkpoint 测试通过。

**Adoption 落地（2026-12-26）**：授权修复链已全部经图运行（Web 与 CLI 入口一致），跨 HTTP 请求用任务级 SQLite checkpoint 恢复；`diagnose` 主流程仍保留既有线性状态机，迁移需单独评估范围与回滚路径。

**统一状态**：新增 `AgentGraphState`，覆盖任务、仓库、Manifest、计划、当前节点、工具调用/结果、验收结果、证据、补丁、审查、授权、轮次、Token、预算、错误和报告。旧 `TaskState` 继续作为任务目录持久化模型，由图节点映射更新。

**核心路由**：

```text
START
  → validate_context
      ├─ 条件缺失/预检失败 → prepare_or_request_input → END/NEEDS_HUMAN
      ├─ 可验收 → run_acceptance
  → supervisor_decide
      ├─ NO_REGRESSION/证据不足 → finalize_report
      ├─ REGRESSION → diagnosis_plan → repair_generate
  → review_patch
      ├─ REVIEW_CHANGES_REQUESTED → repair_generate（受轮次/预算限制）
      ├─ REVIEW_APPROVED → wait_for_human_authorization
  → apply_authorized_patch → reverify
      ├─ 仍退化且有预算 → supervisor_decide/repair_generate
      ├─ 预算/轮次耗尽 → persist_evidence → finalize_report
      └─ 复验通过 → finalize_report
  → END
```

人工授权节点不得由模型自动批准；进程重启后未绑定当前补丁哈希和文件哈希的授权无效。

**落地说明（2026-12-26）**：`graph/repair_nodes.py` 已把授权后的 `apply_repair` 节点适配到既有 `repair_service.apply_authorized_repair`，由修复服务继续承担轮次锁、派生 Manifest、Core 复验和修复结果落盘；`graph/runtime.py` 将节点事件与 Trace span 写入任务目录。Web 旧修复 API 尚未切换到该运行时，因此不能把当前状态表述为全入口图编排完成。

## ADR-004：先建统一工具层，再扩展 MCP

**决策**：所有 Core、文件、Git、补丁、报告和记忆能力先收敛为带名称、输入/输出 Schema、权限级别、超时、重试、写标记和错误类型的工具定义。MCP Server 只是该工具层的标准协议出口。

**P0 只读/受控执行工具**：`inspect_repository`、`inspect_changes`、`check_manifest`、`run_preflight`、`verify_acceptance`、`get_regression_evidence`、`get_task_status`、`export_report`、`list_verification_manifests`、`list_repair_candidates`。其中预检和 Core 验收属于受控执行工具；修复写入仍未开放。

**写工具单独授权**：`apply_approved_patch`、`run_regression_tests`、`reverify` 必须绑定任务、补丁哈希、目标文件版本、授权人、轮次和有效期。

**理由**：避免 LangGraph 节点、Web API、CLI 和 MCP 各自复制路径校验、超时和审计逻辑。

## ADR-005：动态补丁采用“生成对象—确定性门禁—人工授权—隔离复验”

**决策**：Repair Agent 输出结构化补丁候选（目标文件、unified diff、修复目标、预期行为、证据引用、影响范围、风险）。程序依次执行 JSON/Schema 校验、diff 解析、路径白名单、原始文件哈希、语法检查和 Reviewer 语义审查；通过后才生成授权预览。授权后在独立工作区或受控副本应用，并沿用原 Manifest/T0/变异集/expected IDs 复验。

**P0 范围**：优先修复测试代码；业务代码修改必须显式标记为更高风险并单独授权。内置 S01 人工候选保留为离线确定性回归基线，不被 LLM 生成路径替换。

**审计落地（2026-12-26）**：图修复应用前校验候选 UTF-8 字节 SHA-256、人工授权状态和确定性 Reviewer 结果；修复服务完成后，轮次目录额外保存 `patch_candidate.json` 与 `patch_review.json`。历史修复轮没有结构化 Review 文件时，轨迹视图显示“未记录”，不回填虚构通过结论。

**Web 入口落地（2026-12-26）**：`POST /api/tasks/<task_id>/repair` 不再直接调用修复服务，而是先构造授权状态（门禁 + Reviewer 先行，任一失败即拒绝且不建目录），再经 `run_authorized_repair_via_graph` 在任务目录的 `graph_checkpoints.sqlite` 上 `invoke()`/`resume()`；checkpoint 中待审批候选与本次哈希不一致、或任务已进入硬终态时拒绝恢复，防止批准被套用到另一份候选。

## ADR-006：离线 Fake Model 与真实模型调用分离

**决策**：开发、CI 和无 Key 测试使用脚本化模型响应、固定补丁和回放工具结果，验证状态图路由、审批、预算和副作用次数。真实 DeepSeek 或其他模型调用集中执行，记录模型、Prompt 版本、Token、成本和原始轨迹；付费批量 Eval 需本人另行授权。

**理由**：Agent 编排正确性不应依赖网络、模型随机性或余额；真实模型实验是独立证据层。

**A007 落地记录**：新增 `eval/agent_behavior_cases.json` 与 `agent/evaluation/`，离线评分只覆盖确定性路由、工具顺序、授权/Reviewer 前置、预算和残留 Lost；不把规则评测分数解释为真实 LLM 通过率。真实模型 Eval 仍需固定样本、模型/Prompt 版本、温度、成本和人工复核口径。

## ADR-007：任务基础设施先单机持久化，Celery/Redis 后置

**决策**：P1 先实现本地 Job 记录、后台 Worker/线程或子进程、状态查询、超时、取消标记和幂等键；多 Worker、Redis、Celery、Docker Compose 在单机闭环和并发问题明确后引入。

**理由**：当前瓶颈是长验收同步阻塞和状态恢复，不是分布式吞吐；过早引入消息中间件会增加部署和面试讲解复杂度，但不能把本地线程误称为分布式队列。

**落地记录（2026-12-26，A008 slice 1）**：新增 `oracle_guard/agent/jobs.py`，`JobStore` 把记录持久化为 `agent_runs/_jobs/job_*.json`，`JobRunner` 用单进程 `ThreadPoolExecutor` 执行长任务，支持幂等键复用、协作取消（运行中只置 `cancel_requested`，不杀 Core 子进程）、失败记录与 `recover()`——进程重启后把残留 `QUEUED/RUNNING` 记录标为 `INTERRUPTED`，URL 为 `POST/GET /api/jobs`。仍不是分布式队列：无多机 Worker、无任务重投递、无进程内抢占式中断。

## ADR-008：RAG 与长期记忆只接收有证据状态的知识

**决策**：P1 知识片段记录来源、版本、知识类型、案例 ID 和证据状态。长期记忆优先写入 Core 复验通过、授权修复完成或测试明确复现的经验；模型假设、未验证建议和失败猜测单独保存，不参与“已验证经验”召回加权。

**检索方案**：先关键词/BM25 与结构化过滤，再按数据规模引入本地 Embedding 和轻量向量库；通过无检索、关键词、向量、混合检索对照证明收益，不预设向量检索必然更好。

**落地记录（2026-12-26，A008 slice 3）**：`agent/knowledge/` 实现三级证据（`VERIFIED`/`OBSERVED`/`HYPOTHESIS`）、JSONL 记忆库、从任务审计 harvest（仅 `REPAIR_VERIFIED` + `NO_OBSERVED_REGRESSION` + Reviewer 通过写 `VERIFIED`）、BM25 与结构化混合检索，以及 `none`/`keyword`/`hybrid` 离线对照。实测（10 条种子知识、10 个人工用例、k=3、门槛 `VERIFIED`）：recall@3 与 MRR 为 `none` 0.000/0.000、`keyword` 0.900/0.850、`hybrid` 0.900/0.850；放宽到 `OBSERVED` 后 keyword/hybrid 均 1.000。**结论：当前语料规模下关键词检索饱和，暂不引入 Embedding/向量库**；数据量或查询歧义上升后，再以同一对照口径评估向量与混合检索。

## ADR-009：MCP 优先 stdio，A2A 后置

**决策**：P0/P1 间使用官方 MCP Python SDK 实现 stdio Server，先暴露只读验收与报告工具；写修复工具仍保留人工授权和本地边界。A2A 等 MCP、任务状态和报告契约稳定后再作为独立服务协议扩展。

**A006 落地记录**：已使用 `mcp==2.4.1` 的 `MCPServer`/`Client` API 实现 7 个只读工具、2 个 Resources 和 1 个诊断 Prompt；真实 stdio 子进程 Client 测试通过。MCP 层只做协议适配，工具参数校验、错误封装和 trace 仍由 A003 `ToolRegistry` 负责。

## ADR-010：网页继续采用渐进披露

**决策**：非技术首页默认展示目标、Agent 当前动作、业务结论、风险和下一步；LangGraph 图、span、工具 JSON、Prompt、Token、RAG/记忆命中和 Eval 指标放入“专业视图”。所有运行状态来自真实任务/事件/trace，历史回放、离线模拟和真实模型执行必须显式标记。

## ADR-011：分布式队列、容器化与 A2A 后置（A010 范围裁定）

**背景**：任务书 A010 期望 A2A 协议、Redis/Celery 多 Worker、多模型路由与分布式部署。本机 `Get-Command docker` 无结果、无 Redis 服务、无付费模型 Key，任一项目都无法产出“真实运行 + 可复核”的证据。

**决策**：三者全部后置，不以未验证的脚手架代码冒充交付。当前已具备的替代能力：①单机异步 Job（`agent/jobs.py`）覆盖长任务不阻塞页面、幂等、取消、重启标记与续跑；②HTTP API + 只读 MCP Server 覆盖“外部调用验收能力”的协议需求；③离线确定性模型与 DeepSeek 兼容客户端已抽象，接 Key 后可切换。

**触发条件（满足其一再启动）**：单机线程池出现可测量的排队延迟（Job 等待 P95 > 30s）；需要跨机器共享任务状态；需要对真实模型做批量成本/质量对照并已获成本授权；需要对外提供多 Agent 协同协议并有第三方接入方。

**验收方式（届时应满足）**：Redis/Celery 需给出多 Worker 并发压测与故障注入记录；容器化需在目标机器上 `docker compose up` 后跑通真实 Core 任务；A2A 需有 Agent Card、任务生命周期与真实客户端互调用例；多模型路由需有固定样本量、模型版本与成本记录。

## 待验证与授权

- 已安装并验证 `langgraph==1.3.6`、`langgraph-checkpoint-sqlite==3.2.0`、`mcp==2.4.1`；MCP 依赖解析将 `pydantic` 升级并锁定为 `2.14.4`，已刷新 editable 包元数据，`pip check` 无冲突。
- 真实 LLM 动态补丁与多 Agent 调用需要 API Key 和付费调用授权。
- 引入 Docker、Redis/Celery、公网部署、push/release 分别单独确认。
