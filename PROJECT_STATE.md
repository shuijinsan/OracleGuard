# OracleGuard Agent · 项目状态

> 最后更新：2026-12-26 真实模型诊断与真实模型动态补丁（1.20）+ 发布收口
> 当前阶段：**Agent 正规工程化 P0 已完成统一工具层/Trace、LangGraph 状态路由、补丁门禁、确定性 Reviewer、只读 MCP Server、离线 Eval、轨迹面板、Web 授权修复走图运行时（SQLite checkpoint）、单机异步 Job、跨任务记忆与检索对照、SSE 任务事件流、后台任务面板、Job 续跑、Agent 评测工作台；全量 172 项测试通过、HTTP+真实 Core 端到端 10/10、Job 冒烟 9/9、SSE 真实回放 20 事件通过、浏览器 E2E 10/10（后台任务含续跑）与 8/8（评测工作台）；FastAPI 迁移、Docker Compose、分布式队列与真实模型动态补丁待继续；`agent-mvp` 已推送，未创建 Release/公网部署**
> 分支：`main`（`agent-mvp` 已快进合并）；发布：Release `v3.5.0-rc1` + GitHub Pages 静态展示页
> 工作仓库：`projects/PRJ-01_OracleGuard/OracleGuard-github-audit`

## 1. 恢复上下文

- 远端：`https://github.com/shuijinsan/OracleGuard.git`
- 公开仓库：`https://github.com/shuijinsan/OracleGuard`
- 默认分支：`main`；审计基线 HEAD：`7e7ffb5`；标签：`v3.3`
- 许可证：MIT；GitHub Release：暂无（只有 Git tag）
- 原始材料：`../OracleGuard-3.3.zip` 解压副本与 `../../OracleGuard-main.zip` 均保留；GitHub 克隆的 `oracle_guard/`、`tests/`、`mutants/` 与 3.3 压缩包内容哈希一致。
- 本地 `.venv`：Python 3.13.16、pytest 8.3.4。

## 1.5 UX 专项状态（2026-12-25）

- 新页面模块：`oracle_guard/agent/dashboard_html.py`；`web.py` 保留 HTTP API 与同一后端契约。
- 术语模块：`oracle_guard/agent/terminology.py`、`GET /api/terminology`、`docs/agent/UI_TERMINOLOGY.md`。
- 审计记录：`UX_AUDIT.md` 逐项记录首次理解、状态竞争、异步令牌、重复 DOM、结论分层、空证据、ARIA 和响应式整改。
- 浏览器验证：`e2e/ux_walkthrough.py` 使用本机 Edge 执行真实点击；报告 `docs/agent/UX_E2E_REPORT.md`，截图目录 `docs/agent/screenshots/`。
- 最新完整浏览器任务：`og_20261225T142554Z`。一键流程完成配置完整性、运行预检、Core 验收、M012 证据查看、授权修复和同范围复验；修复后 `REPAIR_VERIFIED`，第 1 轮 Lost 为空。
- 自动化结果：`pytest -q tests` 共 102 项通过；E2E 17/17 通过且无业务控制台错误。
- 增量能力：`/api/manifests` 配置候选、规则/AI 解释与 Token 用量、修复前后 T0/T1 分数和 Retained 对比。
- 后续边界：跨目录/跨仓库文件浏览、SSE 实时事件流、任务取消、修复轮内重试、AI 自动修复补丁、跨浏览器 CI E2E 仍在 `TASKS.md` 跟踪。

## 1.6 Web 文件选择与失败重试增量（2026-12-26）

- 新增 `POST /api/manifests/upload`：仅接受安全 `.json` 文件名和 JSON 对象，保存到 `agent_uploads/manifests/`，并在 `/api/manifests` 中以 `source=uploaded` 返回。
- 新增 `GET /api/repair-candidates`：列出 `fixtures/repairs/*.py`；授权修复面板可选择候选并通过既有 `repaired_file` 参数提交。
- 失败任务详情新增“按原配置重试”，使用原 `manifest_path`、`provider` 和请求说明发起新任务；诊断/修复请求执行期间每 1.2 秒刷新任务列表状态。
- 验证：`pytest -q tests` 共 105 项通过；`e2e/web_p2_walkthrough.py` 使用临时仓库和合成失败/待授权任务，Edge 验证上传选中、候选下拉、重试入口 3/3 通过；`UX_SKIP_RUN=1 e2e/ux_walkthrough.py` 回放验证 17/17 通过。
- 证据边界：本轮未执行新的真实 Core 验收或修复子进程；最新真实修复任务仍为 `og_20261225T142554Z`。前端轮询只刷新任务列表状态，不等同 SSE 事件流，也不支持运行中取消。

## 1.7 正规 Agent 工程升级基线（2026-12-26）

- 新增 `AGENT_CAPABILITY_AUDIT.md`：按任务书审计 LLM、Tool Calling、LangGraph、多 Agent、RAG、记忆、MCP、A2A、Eval、Tracing、异步队列、补丁生成、隔离执行和部署等 30 项能力。
- 新增 `ARCHITECTURE_DECISIONS.md`：确认确定性 Core 权威、绞杀者增量迁移、LangGraph 1.x 状态图、统一工具层、补丁哈希授权、离线 Fake Model 优先、MCP stdio 优先和单机 Job 先于 Celery。
- 包索引候选版本：`langgraph==1.3.6`、`langgraph-checkpoint-sqlite==3.2.0`、`mcp==2.4.1`；尚未安装，依赖兼容性和锁定结果待下一阶段验证。
- 本轮实测：`pytest -q tests` 退出码 0（105 个测试点）；`oracle_guard self-check` 返回 `VERIFIED`，Core 范围 65 项，S01 仍为 `REGRESSION/Lost=[M012]`。
- 下一模块：LangGraph Supervisor 状态图；不发起付费模型批量调用，不把预置修复候选称为 LLM 动态补丁。

## 1.8 统一 Tool Registry 与 Trace 骨架（2026-12-26）

- 新增 `oracle_guard/agent/tools/`：`ToolRegistry`、`ToolDefinition`、`ToolContext`、结构化 `ToolCallResult` 和 OpenAI function schema；参数由 Pydantic 校验，写工具强制声明人工审批，未授权时不进入 handler。
- 首批接入 8 个工具：`inspect_repository`、`inspect_changes`、`check_manifest`、`run_preflight`、`verify_acceptance`、`get_task_status`、`get_regression_evidence`、`export_report`，复用现有 Git、Manifest、预检、Core verify、矩阵和报告服务。
- 新增 `oracle_guard/agent/tracing/`：按 span 记录工具名、耗时、状态、错误类型、输入输出摘要和任务元数据，支持 JSONL 落盘及密钥类字段脱敏。
- 新增 `tests/test_agent_tools.py` 10 项测试，覆盖 schema、未知工具、参数错误、写工具审批、trace 脱敏、无 Git 降级、Manifest 缺失/路径穿越、任务状态和预检委托；`pytest -q tests` 全量通过（72+43 个测试点）。
- 边界：本阶段只做工具适配和审计骨架，尚未接入 LangGraph 节点、MCP Server、动态补丁写入或真实模型；`verify_acceptance` 会启动 Core 子进程，但单元测试未触发真实验收。

## 1.9 LangGraph Supervisor 状态图（2026-12-26）

- 经本轮继续开发确认，安装并锁定直接依赖 `langgraph==1.3.6`、`langgraph-checkpoint-sqlite==3.2.0`；`pip check` 无冲突。
- 新增 `oracle_guard/agent/graph/`：`AgentGraphState` 覆盖任务、仓库、Manifest、计划、工具、验收证据、RAG/记忆预留、补丁、审查、授权、轮次、Token、预算、错误和报告字段。
- Supervisor 使用确定性条件路由覆盖预检、验收、诊断、补丁生成、Reviewer、授权等待、修复应用、独立复验、预算耗尽和证据不足；审批未通过时不进入修复节点，恢复后从 checkpoint 继续。
- 节点异常转换为 `FAILED` 状态和 trace error span；提供内存 checkpointer，并验证 SQLite checkpointer 可在新图实例中读取同一线程状态。
- `run_preflight_node` 已通过统一 Tool Registry 接入真实 Manifest 预检边界；其余 Core 验收、诊断、动态补丁、Reviewer 和修复复验节点目前是可注入端口，测试使用确定性 fake handler，不宣称已完成真实动态补丁闭环。
- 新增 `tests/test_agent_graph.py` 7 项测试；全量 `pytest -q tests` 通过（72+50 个测试点）。

## 1.10 离线补丁门禁与确定性 Reviewer（2026-12-26）

- 新增 `oracle_guard/agent/patches/`：`PatchCandidate`、验证报告和 Review 结果契约；Repair Prompt 与结构化 JSON 解析；生成器由调用方注入，本阶段不调用付费模型。
- 补丁执行前门禁覆盖：唯一 T1 路径白名单、原始文件 SHA-256、空补丁/无变化、Python 语法、至少一个断言、危险导入和 `eval/exec/subprocess/socket/requests/pytest.skip/xfail` 等调用、变更行数和 Lost 证据引用。
- 确定性 Reviewer 校验修复目标、预期行为、证据、影响范围和风险说明，并明确“通过静态审查不等于 Core 复验通过”；授权后仍需同范围 Core 复验。
- `graph/patch_nodes.py` 接入 LangGraph 生成与审查节点；测试使用离线 fake generator 验证“生成→门禁→Reviewer→等待人工授权”，未执行补丁写入或 Core 子进程。
- 新增 `tests/test_agent_patches.py` 8 项测试，包含真实 S01 T1 与既有 M012 修复候选的门禁回放；全量 `pytest -q tests` 通过（72+58 个测试点）。
- 未完成边界：尚未接入真实 LLM 补丁生成，也未把图的授权应用节点桥接到 `apply_authorized_repair`；既有授权修复服务和历史真实任务证据仍独立有效。

## 1.11 只读 MCP Server（2026-12-26）

- 安装并锁定 `mcp==2.4.1`；其依赖要求 Pydantic 2.12+，本地环境升级并锁定为 `pydantic==2.14.4`，刷新 editable 包元数据后 `pip check` 无冲突。
- 新增 `oracle_guard/mcp_server/` 与 `oracleguard-mcp` 命令入口，使用 MCP 2.x `MCPServer`/`Client` API 和 stdio 传输；`ORACLEGUARD_REPO_ROOT` 可隔离服务仓库根。
- 通过统一 Tool Registry 暴露 7 个只读工具：仓库检查、Manifest 列表、修复候选列表、Manifest 校验、任务状态、回归证据和报告导出；另提供能力/修复策略 Resources 与 `diagnose_regression` Prompt。
- 工具层同步新增 `list_verification_manifests`、`list_repair_candidates` 两个查询工具，默认注册工具由 8 个增至 10 个，MCP 调用 actor 为 `mcp-client`。
- 新增 `tests/test_mcp_server.py` 2 项测试：进程内 MCP 协议发现/调用，以及真实 stdio 子进程 Client 握手和只读工具调用；全量 `pytest -q tests` 通过（72+60 个测试点）。
- 新增 `docs/agent/MCP_SERVER.md` 与 `docs/agent/mcp-config.example.json`。MCP 不暴露补丁应用、修复执行、上传、删除或任意命令工具；Manifest 业务校验失败通过返回体 `ok=false` 表达，路径/参数/任务缺失等工具异常才是 MCP 协议错误。

## 1.12 离线 Agent Eval 与轨迹视图骨架（2026-12-26）

- 新增 `agent/evaluation/`：确定性轨迹策略评估、任务轨迹聚合、离线评测 Runner 和 `oracleguard-eval` 入口；行为用例位于 `eval/agent_behavior_cases.json`。
- 离线套件覆盖 15 个 Supervisor 路由分支、6 个轨迹/授权/预算策略用例和 10 个注册工具的写暴露检查；当前 CLI 结果为全部 PASS。
- `GET /api/runs/<task_id>` 新增 `trajectory` 聚合字段，专业证据区展示图节点、工具/模型 Span、Token、修复轮次、候选哈希、授权和复验结果；旧任务无 graph/tool span 时显式提示数据缺口。
- 新增 `tests/test_agent_evaluation.py` 4 项测试；全量 `pytest -q tests` 通过（72+64 个测试点），`pip check` 无冲突，Dashboard 脚本通过 Node 语法检查。
- 未完成边界：Web 生产任务尚未接入 LangGraph 图运行和 `TraceRecorder` 落盘；A005 结构化 Reviewer 也未桥接到既有 `apply_authorized_repair`，因此历史修复轮的 Reviewer 列只显示旧修复服务留痕，不虚构审查通过记录。本轮未调用付费模型。
- 远程同步：经本人“都授权，你可以继续”的明确指示，`agent-mvp` 分支已于本轮首次推送到 `origin`（提交范围至 `9a9b63a`）；未创建 GitHub Release、未合并 `main`、未公网部署。

## 1.13 图修复服务桥接与任务 Trace 落盘（2026-12-26）

- 新增 `agent/graph/repair_nodes.py`：仅在 `APPROVED`、授权人非空、Reviewer 通过且候选 SHA-256 一致时，将图内完整候选文本以 UTF-8 字节物化到任务目录，再调用既有 `apply_authorized_repair`。
- 修复服务继续负责轮次预算、Manifest/T1 范围、diff、授权文件、派生 Manifest、Core 子进程和修复结果；图节点把 `RepairResult` 映射为 `reverification_result`，并按 `REPAIR_VERIFIED`、预算耗尽、失败、需人工和可重试回归进行确定性路由。
- 每个修复轮额外写入 `patch_candidate.json` 与 `patch_review.json`；轨迹聚合和 Web run detail 读取结构化 Reviewer，不再把无 Review 证据的旧轮次显示为“门禁通过”。
- 新增 `agent/graph/runtime.py` 任务级运行时：绑定 `agent_runs/<task_id>/`，创建 `trace.jsonl` TraceRecorder、默认工具 Registry，并把 supervisor/node 事件追加到既有 `events.jsonl`；提供 checkpoint 恢复入口。
- 新增 `tests/test_graph_repair_bridge.py` 5 项测试，覆盖未授权零调用、哈希不匹配零调用、图路由到修复服务、真实修复服务/fake Core 审计落盘、任务运行时事件与 trace 落盘；同步扩展轨迹聚合测试。全量 `pytest -q tests` 通过（72+69 个测试点），离线 Eval CLI 仍为 15/15 路由、6/6 轨迹策略、10 工具安全检查 PASS，Dashboard 内嵌 JS 通过 Node 语法检查。
- 未完成边界：现有 Web 授权修复按钮仍直接调用 `apply_authorized_repair`，尚未改为 `create_task_graph_runtime(...).resume(...)`（**该边界已在 1.14 消除**）；跨 HTTP 请求的 SQLite checkpoint 生命周期、A008 异步 Job/SSE 和真实 LLM 补丁批量 Eval 未实现。本轮测试通过 monkeypatch 替换 Core 子进程，未启动新的 40–60 秒真实变异验收。

## 1.14 Web 授权修复接入图运行时与 SQLite checkpoint（2026-12-26）

- 新增 `oracle_guard/agent/graph/web_repair.py`：`build_authorized_repair_state()` 从真实 `task.json`、`diagnosis.json` 与 Manifest 还原任务事实（T1 路径、字节哈希、Lost 证据），先过 `prepare_patch_candidate` 门禁、再过确定性 `review_patch`，任一失败直接抛 `AgentToolError` 并且不创建任何修复目录；`run_authorized_repair_via_graph()` 用任务目录内 `graph_checkpoints.sqlite`（`SqliteSaver` + `setup()`）作为跨请求 checkpoint，绑定 `create_task_graph_runtime(..., extra_services={"apply_authorized_repair": ...})`，无 checkpoint 时 `invoke()`、有 `APPROVAL_PENDING` 时 `resume({approval_status: APPROVED})`。
- checkpoint 级并发保护：已进入硬终态（如 `REPAIR_VERIFIED`/`NEEDS_HUMAN`/`FAILED`）的任务拒绝重复修复；待审批 checkpoint 的候选哈希与本次提交不一致时拒绝恢复，避免把 A 候选的批准套用到 B 候选。
- `web.py` 的 `POST /api/tasks/<id>/repair` 改为调用 `run_authorized_repair_via_graph`，HTTP 响应结构保持兼容，并新增 `graph` 字段（`final_status`、`repair_applied`、`repair_round`、`staged_repair_file`、`checkpoint`、`trace`）；`_rounds()` 输出补充 `review` 与 `candidate_audit`。
- 修复图事件重复写问题：`_supervisor_node` 原先自己 `_persist_events` 一次，节点包装器又写一次，导致 `supervisor_routed`、`graph_node_completed{supervisor}` 双写、轨迹 `graph_nodes` 出现重复节点；本轮移除节点内重复落盘，事件统一由包装器写一次，并在桥接测试中断言 supervisor 事件条数与路由顺序。
- 新增 `tests/test_web_repair_graph.py` 3 项（门禁拒绝零调用零目录、图运行时成功并落 trace/events/checkpoint、pending 哈希不同被拒），改写 `tests/test_agent_web.py::test_repair_endpoint_returns_verified_result` 为真实 `task.json`+Manifest+T1+候选文件的 HTTP 断言；全量 `pytest -q tests` 144 项通过。
- 新增 `e2e/web_repair_graph_smoke.py`：HTTP 真实端到端（诊断 + 授权修复各跑一次真实 Core），10/10 检查通过，任务 `og_20261226T080619Z` 记录 `final_status=REPAIR_VERIFIED`、5 条图 span、8 条图事件、`repairs/round_1/patch_review.json`（`deterministic-policy-v1` approved）、`graph_checkpoints.sqlite`。同一轮脚本复验 `fixtures/repairs/S01_M012_repaired_candidate.py` 仍通过门禁（`gate_ok=True`、`review_approved=True`）。
- 未完成边界：`diagnose` 主流程仍是既有线性状态机（只有授权修复走图）；RAG/长期记忆、异步 Job/SSE、真实 LLM 动态补丁与批量模型 Eval 未实现，离线 fake/回放仍是默认证据层。

## 1.15 单机异步 Job 与重启恢复（2026-12-26，A008 slice 1）

- 新增 `oracle_guard/agent/jobs.py`：`JobStore` 把任务记录持久化到 `agent_runs/_jobs/job_*.json`（原子替换写入），`JobRunner` 用单进程 `ThreadPoolExecutor` 执行长任务；记录含 `kind/payload/status/task_id/error/note/cancel_requested/attempts/created_at/started_at/finished_at/timeout_s/idempotency_key`。
- 幂等键：同一 `idempotency_key` 在 `QUEUED/RUNNING/SUCCEEDED` 状态下直接复用已存在记录（返回 `reused=True`），不会重复启动 Core。
- 取消语义分层：`QUEUED` 取消直接 `CANCELLED` 且 worker 永不执行；`RUNNING` 只置 `cancel_requested` 并注明“不中断运行中的 Core 子进程”，不声称抢占式中断。
- 重启恢复：`recover()` 在 runner 创建时扫描残留 `QUEUED/RUNNING` 记录（且本进程无存活 future），标为 `INTERRUPTED` 并提示可重跑或从任务 checkpoint 续跑；不做静默重试。
- Web 新增 `POST /api/jobs`（202，要求 `manifest`）、`GET /api/jobs`、`GET /api/jobs/<job_id>`（不存在返回 404）；同步 `/api/diagnose` 保留，前端无需改动即可继续用旧路径。
- 验证：新增 `tests/test_agent_jobs.py` 8 项（成功落 task_id、幂等复用、失败记录、启动前取消、运行中协作取消、重启 `INTERRUPTED`、API 列表/校验/404、HTTP 后台诊断），全量 `pytest -q tests` 152 项通过；`e2e/job_smoke.py` 真实 HTTP+真实 Core 9/9 通过（任务 `og_20261226T081411Z`，`REGRESSION`，同幂等键二次提交 `reused=True` 且仅 1 条记录）。
- 未完成边界：无自动续跑（`INTERRUPTED` 只作记录与提示）、无超时强制中断（`timeout_s` 记录在案，Core 超时仍由 worker 预算控制）、无多机 Worker/重投递；RAG 与长期记忆未开始。

## 1.16 跨任务记忆与检索对照（2026-12-26，A008 slice 3）

- 新增 `oracle_guard/agent/knowledge/`：`KnowledgeRecord` 带三级证据（`VERIFIED` / `OBSERVED` / `HYPOTHESIS`）、`KnowledgeStore` 以 JSONL 持久化（默认 `agent_runs/_knowledge/knowledge.jsonl`，运行数据不入库）、`harvest_task`/`harvest_all` 从既有任务 `repairs/round_*/` 审计派生记录。
- 升级规则（ADR-008）：只有 `status=REPAIR_VERIFIED` + `core_decision=NO_OBSERVED_REGRESSION` + Reviewer `approved` 三条同时成立才写 `VERIFIED`；其余修复尝试写 `OBSERVED` 且 `kind=failure_mode`，不参与“已验证经验”召回。
- 检索 `retrieval.py`：`none`（无检索基线）/`keyword`（BM25，中文字符 + bigram + ASCII 词）/`hybrid`（BM25 + 变异体编号、文件名、证据等级结构化加权），默认 `min_evidence=VERIFIED`，返回命中理由与来源。
- 离线对照 `evaluation.py` + `python -m oracle_guard.agent.knowledge --compare`：10 条人工种子知识、10 个人工用例，k=3、门槛 VERIFIED 时，`none` recall@3 = 0.000 / MRR 0.000，`keyword` 0.900 / 0.850，`hybrid` 0.900 / 0.850；唯一未命中用例 C009 的目标记录只有 `OBSERVED` 证据，把门槛放宽到 `OBSERVED` 后 keyword/hybrid 均升到 1.000。**结论：本数据集上关键词检索已饱和，结构化加权没有可测增益，尚无证据支持引入向量检索。**
- 接入：`GET /api/knowledge?q=&mode=&top_k=&min_evidence=`；授权修复入口在建图状态时检索知识并写入 `retrieved_knowledge`（检索失败只降级为空，不阻塞修复），修复响应新增 `knowledge_hits`。
- 验证：新增 `tests/test_agent_knowledge.py` 7 项（持久化去重、harvest 证据分层、模式与证据门槛、结构化加权排序、分词、离线对照真实数字、API 400/命中），全量 `pytest -q tests` 159 项通过；本机 `--harvest` 扫描 11 个历史任务生成 8 条记忆记录（10 条种子 + 8 条记忆 = 18 条）。
- 未完成边界：无向量检索、无 Embedding、无跨会话记忆压缩；`OBSERVED` 记录默认不可召回，需显式放宽门槛；Job 仍无自动续跑。

## 1.17 SSE 任务事件流（2026-12-26，A009 slice 1）

- 新增 `GET /api/streams/tasks/<task_id>?since=<seq>&timeout_s=<s>`：以 `text/event-stream` 逐条推送任务 `events.jsonl`，`since` 支持断点续读，任务进入终态（`REPAIR_VERIFIED`/`REPAIR_BUDGET_EXHAUSTED`/`AWAITING_REPAIR_AUTHORIZATION`/`NEEDS_HUMAN`/`FAILED`/`COMPLETED`）或超时（上限 30s）后发送 `event: end` 帧并关闭连接；客户端断开只结束该连接，不影响任务。
- 仍是标准库实现，没有迁移 FastAPI：单机 loopback、无认证、无并发压测数据，暂不引入 Web 框架依赖。
- 验证：新增 `tests/test_agent_web_stream.py` 4 项（重放并在终态收尾、`since` 断点、无终态时超时收尾、未知任务 404），全量 `pytest -q tests` 163 项通过；真实任务 `og_20261226T080619Z` 通过 SSE 回放 20 条事件 + `end` 帧（`status=REPAIR_VERIFIED`）。
- 未完成边界：仪表盘前端仍在轮询，未接 `EventSource`；Dockerfile/Compose 未做（本机无 Docker，写了也无法验证，按“不交付未验证产物”原则暂缓）；完整 Eval 工作台未开始。

## 1.18 后台任务面板与 SSE 前端接入（2026-12-26，A009 slice 2）

- 仪表盘新增“后台任务”页：填写 Manifest / 本次目标 / 幂等键即可把长验收提交到 `POST /api/jobs`，左侧列出最近任务（状态、类型、关联验收任务、时间），右侧显示任务状态与关联验收任务链接，并用 `EventSource` 订阅 `GET /api/streams/tasks/<id>` 实时追加事件（单条截断 140 字符，保留最近 40 条）。
- 任务进入终态后停止轮询并同步刷新任务列表与“任务记录”，避免列表状态残留 `RUNNING`。
- 术语复用：任务状态的内部枚举经既有 `terminology` 映射显示为业务中文（如 `AWAITING_REPAIR_AUTHORIZATION` → “等待确认修复方案”）。
- 验证：新增 `e2e/jobs_panel_walkthrough.py`（Playwright + 本机 Edge，headless）：打开“后台任务”页、真实提交一次后台验收、等待 `SUCCEEDED`、校验关联任务链接与 SSE 事件 ≥3 条、截图 `docs/agent/screenshots/14-jobs-panel.png`、断言无控制台错误，7/7 通过（任务 `og_20261226T083108Z`）；Dashboard 内嵌 JS 通过 `node --check`；全量 `pytest -q tests` 163 项通过。
- 未完成边界：任务详情页（“任务记录”）仍走轮询，未统一到 SSE；“后台任务”页只支持 `diagnose` 类 Job，修复类仍走同步 HTTP。

## 1.19 Agent 评测工作台与 Job 续跑（2026-12-26，A009 slice 3 / A008 slice 4）

- **评测工作台**：新增 `GET /api/eval/cases`（列出 `eval/` 下带 `route_cases`/`trajectory_cases` 的用例文件）与 `POST /api/eval/run`（复用 `run_offline_eval`，返回路由/轨迹策略/工具安全三项指标、逐条用例期望与实际、`generated_at` 与证据边界说明）。路径参数经 `resolve_within` 限制在仓库内，非 `.json`、不存在、越界一律 400。前端新增“Agent 评测”页：选择用例文件、一键运行、指标卡与 21 条用例明细表（`14-jobs-panel.png` 同级的 `15-eval-workbench.png`）。
- **Job 续跑**：`JobRunner.resume(job_id)` 只接受 `FAILED`/`CANCELLED`/`INTERRUPTED`，以原 `payload` 新建记录并写入 `resumed_from`、`resume_count`、继承 `attempts`，幂等键变为 `<原键>#resume<n>` 以免复用已终态记录；运行中与已成功任务直接拒绝（`JobNotResumable`）。接口 `POST /api/jobs/<id>/resume` 返回 202，未知 job 404，不可续跑 409。前端在失败/取消/中断任务详情页出现“重新入队（续跑）”，并显示续跑来源。
- **诚实边界（写进接口与页面）**：Job 续跑是“同一配置重新执行”，不恢复 Worker 内存；带 SQLite checkpoint 的图任务由 `graph/web_repair.py` 负责断点续跑，两条路径不互相冒充。评测工作台是规则与契约回归门禁，不是大模型 benchmark。
- **验证**：新增 `tests/test_agent_web_eval.py`（6 项）与 `tests/test_agent_jobs.py` 续跑 3 项，全量 `pytest -q tests` **172 项通过**；`e2e/eval_workbench_walkthrough.py`（真实 Edge headless）8/8 通过，`e2e/jobs_panel_walkthrough.py` 扩展续跑切片后 10/10 通过（真实 Core 任务 `og_20261226T084435Z`，续跑来源 `job_30a86d9b937540a4`）。
- **未做**：FastAPI 迁移、Dockerfile/Compose（本机无 Docker，无法验证）、任务详情页改走 SSE、记忆压缩、规模变大后的向量检索对照；A010 的 Redis/Celery、A2A、多模型路由与分布式部署按 ADR-011 后置。

## 1.20 真实模型诊断与真实模型动态补丁（2026-12-26，A005 收口）

- **发布收口（本轮前三项授权事项）**：`main` 从 `7e7ffb5` 快进合并到 `69b29f2` 并推送；`docs/index.html` 静态展示页（固定 S01 数据 + 门禁表 + 截图 + “不做/做不到”清单）以 `e307f4b` 推送到 `main`，GitHub Pages 源设为 `main:/docs`，构建状态 `built`，`https://shuijinsan.github.io/OracleGuard/` 返回 HTTP 200；Release `v3.5.0-rc1` 已创建（target `main`）。可执行服务未公网暴露：它只绑 `127.0.0.1`、校验 loopback Host 且会跑真实 Python 子进程，把这种服务挂到公网与现有安全设计冲突，因此公网这一项交付的是静态展示页而不是在线服务。
- **真实模型诊断（DeepSeek，非 mock）**：`--max-model-calls 1` 时模型来不及“先调工具再 submit”，预算内未提交合法诊断，`model_status=fallback`、`calls=0`，落回确定性解释——这是重要的失败事实，不是缺陷修补。放宽到 `--max-model-calls 4 --max-tool-calls 4` 后，任务 `og_20261226T085702Z` 首次真实成功：`provider=deepseek`、`model_status=ok`、`calls=2`、`prompt 2679 / completion 740 / total 3419`，摘要正确指出 M012 由 KILLED→SURVIVED 且新增 4 个 gained 不能抵消丢失。
- **真实模型补丁生成器（新增生产代码）**：此前 `patch_generator` 只有测试注入的 fake，生产链路是空的。新增 `oracle_guard/agent/patches/model_generator.py`（`ModelPatchGenerator` 用 `DeepSeekChatClient` 发无工具请求、记录 usage 与 `stats()`）与 `oracle_guard/agent/graph/model_repair.py`（`build_model_repair_state` 从 `task.json`+`diagnosis.json` 还原 T1 路径与哈希 → 路由 `generate_patch`；`run_model_repair_via_graph` 注入生成器与 `apply_authorized_repair`，遇 `AWAITING_REPAIR_AUTHORIZATION` 以显式授权恢复 → 真实 Core 复验）。同时补齐：`DeepSeekChatClient.complete(messages, tools=None)` 支持无工具调用与 `max_tokens`；`OfflinePatchRequest.target_content` 让 prompt 带上 `<<<FILE` 原文；`patch_nodes.generate_patch_node` 读取 T1 正文（读不到即 `TargetFileUnreadable`/`FAILED`）。
- **两次真实失败与修复（门禁不放宽）**：第 1 次模型输出在 8192 `max_tokens` 下被截断（`Unterminated string`）→ 改为 `max_tokens=4096` 并要求完整文件；第 2 次 `evidence_refs must be a list`（模型给逗号串）→ 在解析层加 `_as_list` 归一（逗号/中文逗号/分号/换行），`impact_scope`、`risk_notes` 同法处理，门禁本身未降低任何一项。这两次失败的候选与门禁报错都留在该任务目录里作为负向样本。
- **干净单任务真实全链路**：新任务 `og_20261226T090103Z`，真实诊断（`calls=2`、`total 3715`、`t1=0.9091`、`lost=["M012"]`）+ 真实模型补丁（`calls=1`、`total 1628`）→ 补丁门禁通过 → 确定性 Reviewer `approved=true`（仅 info `CORE_REVERIFY_REQUIRED`）→ 授权恢复 → 真实 Core 复验 `REPAIR_VERIFIED`，`task.json` 记 `repair_round=1`，并落盘 `repairs/round_1/{authorization.json,candidate_test.py,patch_candidate.json,patch_review.json,repair.diff,repair_manifest.json,repair_result.json,repair_summary.md,verify}`。这些任务目录在 `agent_runs/`（`.gitignore` 忽略），不入库。
- **成本口径（按实测 token，不编造金额）**：单次真实诊断 3.4–3.7k tokens，单次真实补丁约 1.6k tokens；本会话真实调用总量约 15k tokens 量级。`estimated_cost` 字段仍为 `None`——没有接入价目表换算，就不写“花了多少钱”。
- **测试**：新增 `tests/test_agent_model_repair.py` 5 项（状态还原路由、无 lost 拒绝、已终态拒绝、图内 生成→门禁→Reviewer→授权→apply 全链路、门禁拒绝时不得触达 apply）与 `tests/test_agent_patches.py` +2；全量 `pytest -q tests` **179 项通过**。
- **未做**：模型生成补丁目前只有 Python 入口 `run_model_repair_via_graph`，未暴露 HTTP/CLI 正式入口；模型输出仍按不可信数据处理，门禁与 Core 复验不放宽；`estimated_cost` 计费换算未做。

## 2. 已验证基线与 M1 结果

### Core 基线

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m oracle_guard check
.\.venv\Scripts\python.exe -m oracle_guard self-check --out assurance\audit_phase1_selfcheck_20261225
```

- 初始 Core：`65 passed`；`INTEGRITY OK checked 44`；Self-check `VERIFIED`。
- S01：MS `63.6% -> 90.9%`，Lost=`["M012"]`，Gained=`M006-M009`，Core 退出码 1 为预期拦截。

### Agent M1

新增 `oracle_guard/agent/`：

- `contracts.py`：任务状态、预算、Git/证据/诊断/用量模型。
- `storage.py`：`task.json` 与 `events.jsonl` 原子写入。
- `git_tools.py`：固定参数的只读 Git 上下文。
- `guard_tools.py`：Core verify 子进程适配、路径限制、Lost 证据读取、修复工单渲染。
- `diagnosis_agent.py`：离线解释器、DeepSeek OpenAI 兼容 Tool Calling 客户端、只读证据工具、模型失败降级。
- `agent_service.py`：状态机、Core 退出码映射、诊断与工单落盘。
- `cli.py` / `__main__.py`：`python -m oracle_guard.agent diagnose` 入口与 `.env` 读取。

新增 `tests/test_agent_m1.py` 6 项测试。最终全量：

```text
71 passed in 47.18s
```

真实 S01 Agent 运行：

```text
task_id: og_20261225T084324Z
status: AWAITING_REPAIR_AUTHORIZATION
core_decision: REGRESSION
core_exit_code: 1
lost: M012
```

产物：`agent_runs/og_20261225T084324Z/`（`diagnosis.json`、`summary.md`、`repair_task.md`、`events.jsonl`、`task.json`、`core/`）。

DeepSeek 已完成真实联调：

- `og_20261225T091509Z`：`model_status=ok`，模型 `deepseek-flash`，2 次模型调用，3274 total tokens。
- `og_20261225T091546Z`：`model_status=ok`，模型 `deepseek-flash`，2 次模型调用，3175 total tokens。
- 两次均正确引用 Core 结果：M012 从 KILLED 退化为 SURVIVED，M006–M009 的 Gained 不抵消 Lost。

显式选择 `--provider deepseek` 且无 Key 时返回配置错误；模型运行时异常会降级为确定性解释且不改变 Core 判定。首次真实模型输出为英文，已补充中文输出约束（后续运行生效）。

### Agent M2

新增授权修复与复验能力：

- `repair_service.py`：授权校验、修复轮次预算、候选测试复制、统一 diff、授权记录、派生 manifest、Core 复跑和修复结果落盘。
- `cli.py repair`：`python -m oracle_guard.agent repair` 入口。
- `fixtures/repairs/S01_M012_repaired_candidate.py`：S01 受控修复候选，恢复两个二元列表参数用例并保留 M006–M009 新增场景。
- `tests/test_agent_m2.py`：授权记录、派生 manifest、未授权拒绝等 2 项测试。

全量测试：

```text
73 passed in 35.60s
```

真实修复任务：`og_20261225T091546Z` 第 1 轮。

```text
status: REPAIR_VERIFIED
core_decision: NO_OBSERVED_REGRESSION
core_exit_code: 0
mutation_score: T0 63.6% -> repaired T1 100.0%
lost: []
retained includes: M012
gained: M006-M009
```

产物目录：`agent_runs/og_20261225T091546Z/repairs/round_1/`，包含 `candidate_test.py`、`repair.diff`、`authorization.json`、`repair_manifest.json`、`repair_result.json`、`repair_summary.md` 和 Core 原始 `verify/`。

派生 manifest 保持 baseline、T0、mutants、expected IDs 与依赖绑定不变；只有被授权修复的 T1 候选路径和 SHA-256 更新，并通过 `repair_lineage` 记录父 manifest、原 T1 哈希和修复轮次。这里的“同范围”指同一 P/T0/冻结变异集/expected IDs，不要求修复后的 T1 字节哈希不变。

### Agent Demo v0.3 可展示层

在 M2 后补齐“别人拿到仓库能直接运行和演示”的入口，按本人要求不接入 Codex：

- `web.py`：仅使用 Python 标准库的本地 HTTP 服务和单页控制台，绑定 `127.0.0.1`，支持任务列表、诊断详情、Lost 证据、修复轮次、diff/授权记录展示和页面授权修复。
- `demo_service.py` / `cli.py demo`：一条命令完成 S01 诊断、显式授权、修复副本、派生 manifest 和复验。
- `cli.py serve`：启动控制台并自动打开浏览器。
- `START_HERE.md`：安装、双击脚本、手动命令、3 分钟展示话术、代码地图和能力边界。
- `setup.bat`、`run_demo.bat`、`start_dashboard.bat`：Windows 双击入口。
- `tests/test_agent_web.py`：5 项 HTTP 边界测试。

最终全量：

```text
78 passed in 36.57s
```

一键 Demo 真实任务：`og_20261225T103416Z`，`demo_outcome=REPAIR_VERIFIED`，Lost 为空，修复轮次目录为 `agent_runs/og_20261225T103416Z/repairs/round_1/`。

控制台启动：

```powershell
.\start_dashboard.bat
# 或
.\.venv\Scripts\python.exe -m oracle_guard.agent serve
```

一键 CLI 演示：

```powershell
.\run_demo.bat
# 或
.\.venv\Scripts\python.exe -m oracle_guard.agent demo --authorize-repair
```

## 2.1 全面产品化审计增量

- 审计报告：`PROJECT_AUDIT.md`。
- 任务台账：`TASKS.md`。
- 审计开始时全量 `78 passed`、`INTEGRITY OK checked 44`，但 `oracle_guard self-check` 因仍要求全量 tests 恰好 65 项而返回 `NOT_VERIFIED`。
- 已将 Core 发布自检范围固定为 6 个原始测试文件、65 项；Agent 测试由 `pytest -q tests` 全量执行。
- 更新 `tests/selfcheck_inputs.json` 中 `oracle_guard/selfcheck.py` 哈希，并新增 `tests/test_release_scope.py` 防止范围回退。
- 自检修复后：

```text
79 passed in 37.88s
self-check: VERIFIED
certificate: assurance/audit_phase2_selfcheck_fixed/certificate.json
S01: REGRESSION, lost=[M012], gained=[M006-M009], 63.64% -> 90.91%
```

- 随后完成验收报告导出：新增 `report_service.py`，支持 `GET /api/runs/<task_id>/report?format=md|json`，详情页提供 Markdown/JSON 下载入口；报告只读取已持久化证据，不重新判定 Core 结果。
- 本地 Web 增加 loopback Host 校验，拒绝伪造外部 Host；新增报告与 Host 测试 3 项，当时全量 `82 passed`。
- 新增 `matrix_service.py` 和 S01 错误样本对比矩阵：聚合初始验收/各修复轮次的 `verify_result.json` 与冻结变异目录，支持分类筛选、关键词搜索、卡片证据懒加载和 M012 行为见证展示。
- 真实任务 `og_20261225T103416Z` 聚合结果：初始 `REGRESSION`，`LOST=1`、`GAINED=4`、`RETAINED=6`，Lost 为 M012；修复第 1 轮 `NO_OBSERVED_REGRESSION`，`GAINED=4`、`RETAINED=7`。
- 新增 Manifest 执行前完整性预检：`POST /api/preflight` 复用 Core 的 `verify_verification_manifest()`，页面可在耗时验收前检查路径、字节哈希、函数哈希、T0/T1、冻结变异绑定；S01 实测 `ok=True`、`checked=30`、11 个预期样本、无 failures，新增 2 项接口测试。
- 补齐诊断异常闭环：损坏/缺失的 `verify_result.json` 和 verify 超时会将任务置为 `FAILED` 并写入 `verify_failed`/`verify_timeout` 事件；任务详情展示错误原因、stdout/stderr/timeout 日志和最近事件，新增 3 项回归测试。
- 授权修复轮采用同一失败闭环：超时或不可读复验结果会写入该轮 `repair_result.json`、`repair_summary.md` 和 `repair_failed` 事件，`RepairResult.error` 与轮次日志可通过 API/页面查看，新增 2 项回归测试。
- 补齐“不可判定”证据链：Core 逐项结果新增 `junit_error`；Agent 适配层在缺少 `verify_result.json` 时回退读取基线预检/完整性 `run_manifest.json`；Web 展示预检状态、完整性 failures、无效/缺失样本和 XML 解析错误，修复轮保留 `reason/excluded`，新增 4 项测试。
- 新增快速运行预检：`oracle_guard/preflight.py` 复用 Core `run_suite`，先验 Manifest 再在未变异基线上运行 T0/T1；提供 CLI `preflight-manifest`、`POST /api/runtime-preflight` 和页面“基线试跑”按钮。真实 S01：T0 8 tests、T1 10 tests 均通过，新增 4 项测试。

```text
全量 pytest：100 项通过（最终命令退出码 0）
INTEGRITY OK checked 44
Core self-check：VERIFIED，冻结 Core 65 项
```

### 2.2 Release Candidate 工程化与文档收口

- 新增 `pyproject.toml`，包名为 `oracleguard`，版本 `3.4.0rc1`，声明 Python `>=3.10` 和 `oracleguard`、`oracleguard-agent` 两个 console scripts。
- 新增 `.github/workflows/ci.yml`：Windows + Python 3.13，editable install、完整性检查、全量 pytest 和 Core self-check；尚未 push，因此没有远程 CI 运行记录。
- 新增 `eval/agent_eval_cases.json` 与 `tests/test_agent_eval_manifest.py`：E001–E011 离线场景映射自动化测试和真实证据目录。
- 新增产品与交付文档：`PRODUCT.md`、`PRD.md`、`PRODUCT_DESIGN.md`、`SOLUTION_COMPARISON.md`、`AGENT_DESIGN.md`、`AI_EVALUATION.md`、`ACCEPTANCE_CRITERIA.md`、`RESUME_EVIDENCE.md`、`QUALITY_REPORT.md`、`FINAL_ACCEPTANCE_REPORT.md`、`docs/agent/BAD_CASES.md`。
- README 中英文、`CHANGELOG.md` 和 `TASKS.md` 已同步当前状态。
- 因 `__main__.py`、`runner.py`、`verify_cmd.py` 和 `selfcheck.py` 在预检/证据链增量后变化，已按既有机制刷新 `tests/selfcheck_inputs.json` 哈希；刷新后 self-check 为 `VERIFIED`。
- 现有 `.venv` 中执行 `pip install -e . --no-deps` 成功，`oracleguard --help` 与 `oracleguard-agent --help` 可运行；这不等同于全新虚拟环境安装验证。
- 下一优先级：任务取消与失败轮恢复、通用验收工作台文件表单、实时进度、浏览器截图 E2E、干净环境安装和 Agent 统一工具事件。
- 按本人要求不接入 Codex；后续只做通用 CLI、JSON、CI/Hook 等质量门禁接口。

## 3. 运行命令

```powershell
cd C:\Users\mijj5\Downloads\WINTER2027\projects\PRJ-01_OracleGuard\OracleGuard-github-audit
$env:PYTHONPATH = (Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"

# 离线 M1
.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --request "AI 修改测试后验证原有检测能力是否退化" `
  --provider deterministic

# DeepSeek：先在 .env 配置 DEEPSEEK_API_KEY / DEEPSEEK_MODEL
.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --provider deepseek

# M2：对已有诊断任务应用完整修复候选并复跑
.\.venv\Scripts\python.exe -m oracle_guard.agent repair `
  --task-dir agent_runs\<task_id> `
  --repaired-file fixtures\repairs\S01_M012_repaired_candidate.py `
  --authorized-by local-user `
  --authorize-repair

# 测试
.\.venv\Scripts\python.exe -m pytest -q tests
```

默认 Agent CLI 成功执行诊断时退出 0，Core 的 1/2 保存在结果中；CI 如需透传 Core 退出码，加 `--propagate-core-exit`。

## 4. 当前状态机

```text
CREATED
 -> COLLECTING_GIT
 -> VERIFYING
 -> ANALYZING_EVIDENCE
 -> COMPLETED                         # exit 0 / NO_OBSERVED_REGRESSION
 | AWAITING_REPAIR_AUTHORIZATION      # exit 1 / REGRESSION
 -> REPAIR_RUNNING                    # M2 显式授权后复制候选并复跑
 -> REPAIR_VERIFIED                   # 修复后无 Lost
 | AWAITING_REPAIR_AUTHORIZATION      # 仍有 Lost 且还有修复轮次
 | REPAIR_BUDGET_EXHAUSTED            # 超过最大修复轮次
 | NEEDS_HUMAN                        # exit 2 / INCONCLUSIVE / 契约问题
 | FAILED                             # 超时、缺结果、IO/配置异常
```

M2 不直接改写原 T1，不更新冻结变异集、expected IDs、P 或 T0；授权记录是本地审计凭证，不等同于身份认证或密码学审批。

## 5. 后续候选（未开始）

1. 从完整候选文件升级为受控 unified diff/补丁应用；不接入 Codex，除非本人后续明确改变要求。
2. 合法业务删除审批：保留原 REGRESSION 证据，批准契约变更后生成新版本 manifest/验证范围。
3. 增加任务恢复命令：按 `task_id` 读取 `task.json/events.jsonl` 继续。
4. 积累 Agent Eval A–G 案例，比较 Manual、固定 Workflow 与 Agent 的修复成功率、轮次、Token 和误改冻结锚点次数。
5. 若要公开发布，再补 GitHub Actions、敏感信息扫描、中英文 README 总入口、CHANGELOG、Release 和演示截图；发布需本人单独授权。

## 6. 发布前仍未完成

- Agent Eval A–G 数据集与 Manual/Workflow/Agent 对照实验。
- 通用 CLI/JSON/MCP/Hook 或 GitHub Actions 质量门禁集成；不接入 Codex。
- 中英文 README 总入口、架构图、PRD、技术设计、安全边界、CHANGELOG、面试问答。
- GitHub Push、Release 和公开仓库敏感信息扫描；发布需本人单独授权。

## 7. 关键约束

- Agent 只能解释和调用受控工具；Core 负责最终验收判定。
- 不得让修复模型修改 M、expected IDs、P、比较规则或冻结哈希。
- 仓库代码、注释、测试输出和模型输出均视为不可信数据。
- 当前执行隔离是临时目录/最小环境变量，不是容器沙箱。
- 考试窗口 1/5–1/8 的开发强度仍需本人确认；未确认前不扩大功能范围。
