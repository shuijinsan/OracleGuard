# Changes

## 3.5.0rc2 — P0 安全与状态机整改

不改 Core 判定契约，只修「授权与执行」这一层的真实缺陷：跨轮审批残留、审批只有布尔、证据被自动补全、模型修复未分阶段、Web 无 CSRF 防护。逐条证据见 `docs/agent/P0-整改记录-20261226.md`。

### Fixed

- `apply_authorized_repair_node` 在非终态分支保留 `approval_status=APPROVED`/`authorized_by`/`repair_applied`，导致第 2 轮可用第 1 轮授权执行新补丁。现在归档本轮并重置全部审批字段，第二轮必须重新授权。
- `generate_patch_node` 把全部 Lost ID 合并进 `evidence_refs`，使 Reviewer 的「未处理丢失证据」检查永不可达。现在分别保存模型引用、系统要求与审查确认三组证据，`auto_filled=false`。
- `run_model_repair_via_graph` 传 `authorized_by` 即自动批准并执行。现在拆为 `propose_model_repair` 与 `apply_approved_repair` 两阶段。
- `apply_approved_repair` 默认服务名未导入（`NameError`）、从磁盘读回的提案取 scope 为空（`SCOPE_VIOLATION`）——均由真实 E2E 暴露并修复。
- `repair_history` 只保留最后一轮，现改为累加，第二轮失败后仍可追溯。

### Added

- `agent/sandbox.py`：容器隔离执行器（只读代码快照、非 root、`--network none`、CPU/内存/PID 限制、超时后删容器清进程树），挂载前剔除 `.env`/`.git`/`.venv`/`agent_runs`；无运行时**不降级**，`probe()` 如实报 `UNAVAILABLE`。`sandbox-check` 子命令与 `GET /api/sandbox` 暴露真实可用性。
- `agent/authorization.py`：绑定 task/round/candidate SHA-256/验收契约摘要/有效期的审批令牌，14 个稳定错误码；文档写明「篡改可检测，非密码学签名」。
- `agent/execution_gate.py`：Web、CLI、Python API 与 LangGraph 共用的唯一执行门禁（预算、路径、磁盘字节哈希、令牌、作用域）。
- `agent/quality.py`：修复质量独立口径（恢复率、新增能力保留率、二次退化、最终检出率），不改 Core 判定。
- `agent/contract_changes.py`：业务契约变更流程（删功能、改预期、测试路径变化、范围调整），记录版本与 `supersedes` 链。
- `agent/web_security.py`：loopback Host + Origin/Referer 校验、per-process CSRF 令牌、1MB 请求体上限、统一安全响应头。
- `agent/repair_stages.py`：Web/CLI 共用的 `propose_stage`/`approve_stage`；`scripted` 为文档化的回放替身（零 token 演示）。
- Web：`/api/session`、`POST /api/runs/<id>/repair/propose`、`POST /api/runs/<id>/repair/approve`。CLI：`propose-repair`、`approve-repair`。
- 测试 +45：`test_agent_authorization.py`(10)、`test_agent_multiround.py`(7)、`test_agent_quality.py`(8)、`test_agent_web_security.py`(9)、`test_agent_web_stages.py`(7)、`test_agent_model_repair.py` 扩到 8。
- `scripts/e2e_staged_approval.py`、`scripts/e2e_web_stages.py`：真实 Core 两阶段与 HTTP 闭环脚本。

### Notes

- 全量 `pytest -q tests` **231 passed**。
- 真实 Core 证据：`og_20261226T101859Z`（Python 两阶段）、`og_20261226T102443Z`（CLI 两阶段）、`og_20261226T102735Z`（HTTP 闭环），均从 `REGRESSION`/`lost=[M012]` 走到 `REPAIR_VERIFIED`、质量 `RECOVERED`（恢复率与新增能力保留率均 1.0）。
- 真实模型（DeepSeek）两阶段链路本轮未重跑；`scripted` 输出一律标 `source=scripted-fixture`，不作为模型能力证据。
- `pyproject.toml` 版本对齐到 `3.5.0rc1` 之后的 `3.5.0rc2`。

## 3.5.0rc1 — Agent 工程化加固（agent-mvp）

在不改变 Core 判定原则的前提下，把线性 Demo 升级为可审计的 Agent 工程：统一工具层与 Trace、LangGraph Supervisor 状态图、动态补丁门禁与确定性 Reviewer、只读 MCP Server、离线 Agent Eval 与轨迹面板、授权修复走图运行时（SQLite checkpoint）、单机异步 Job 与续跑、跨任务记忆与检索对照、SSE 任务事件流、后台任务面板与评测工作台。

### Added

- `oracle_guard/agent/tools/`、`tracing/`：Pydantic 参数校验、写工具审批门禁、JSONL trace 与密钥脱敏。
- `oracle_guard/agent/graph/`：Supervisor 条件路由、审批中断/恢复、节点事件与 span、`graph/web_repair.py` 从持久化证据还原并跨请求续跑修复。
- `oracle_guard/agent/jobs.py`：持久化后台任务、幂等键、协作取消、重启标记 `INTERRUPTED`、`resume()` 续跑与 `POST /api/jobs/<id>/resume`。
- `oracle_guard/agent/knowledge/`：三级证据记忆、任务 harvest、BM25 与结构化混合检索、`none`/`keyword`/`hybrid` 对照。
- `GET /api/streams/tasks/<id>`：SSE 事件流（`since` 断点、终态/超时收尾）。
- `GET /api/eval/cases`、`POST /api/eval/run` 与仪表盘“Agent 评测”页。
- `mcp_server/`：7 个只读工具、2 个 Resources、1 个诊断 Prompt，stdio 入口与真实子进程测试。
- 浏览器 E2E：`e2e/web_repair_graph_smoke.py`、`e2e/job_smoke.py`、`e2e/jobs_panel_walkthrough.py`、`e2e/eval_workbench_walkthrough.py`。

### Added（真实模型链路）

- `oracle_guard/agent/patches/model_generator.py`：生产用 `ModelPatchGenerator`，通过 DeepSeek OpenAI 兼容接口做无工具补丁生成，记录 usage 与调用统计。
- `oracle_guard/agent/graph/model_repair.py`：从 `task.json`/`diagnosis.json` 还原 T1 路径与哈希，路由到 `generate_patch`，授权恢复后走真实 Core 复验。
- `DeepSeekChatClient.complete(messages, tools=None)` 支持无工具调用与 `max_tokens`；`OfflinePatchRequest.target_content` 把 T1 正文注入 prompt；`patch_nodes.generate_patch_node` 读取 T1 正文，读不到即失败。
- `parse_structured_patch` 增加 `_as_list` 归一（逗号/中文逗号/分号/换行），`impact_scope`、`risk_notes` 同法处理；门禁条款未放宽。

### Fixed

- 模型输出在 8192 `max_tokens` 下被截断（`Unterminated string`）→ 默认生成 `max_tokens=4096` 并显式要求完整文件。
- 模型把 `evidence_refs` 写成逗号串导致门禁报 `evidence_refs must be a list` → 在解析层归一为列表，而不是放宽校验。

### Notes

- 全量 `pytest -q tests` 179 项通过（新增 `tests/test_agent_model_repair.py` 5 项与 `tests/test_agent_patches.py` 2 项）。
- 真实模型证据：任务 `og_20261226T090103Z` 真实诊断 2 次调用 / 3715 tokens（`lost=["M012"]`、`t1=0.9091`），真实模型补丁 1 次调用 / 1628 tokens，门禁通过、Reviewer `approved=true`、授权后真实 Core 复验 `REPAIR_VERIFIED`。任务目录在 `agent_runs/`，被 `.gitignore` 忽略，不入库。
- 失败样本同步保留：`og_20261226T085702Z` 两次模型补丁尝试分别因截断与 `evidence_refs` 格式被拦下，终态 `NEEDS_HUMAN`，未用放宽门禁换取“成功”。
- 成本只报实测 token（诊断 3.4–3.7k、补丁约 1.6k），`estimated_cost` 仍为 `None`：未接入价目表就不写金额。
- 发布：`main` 已快进合并，Release `v3.5.0-rc1` 与 GitHub Pages 静态展示页（`docs/index.html`）上线；可执行服务不公网暴露。
- A010（Redis/Celery、A2A、多模型路由、分布式部署）按 ADR-011 后置，未以未验证脚手架充数。

## 3.4.0rc1 — Agent MVP 与产品化收口

发布候选分支：`agent-mvp`。本版本不改变 Core 的 Lost/Gained/INCONCLUSIVE 判定原则，主要增加 Agent 编排、本地工作台、证据导出、预检、失败闭环、打包和离线 Eval 资产。

### Added

- Agent 诊断工作流、任务持久化、事件记录、离线解释和 DeepSeek OpenAI 兼容 Tool Calling。
- 人工授权修复流程：授权记录、unified diff、候选测试隔离、派生 Manifest、同范围复验和修复轮摘要。
- 基于 Python 标准库的本地 Web 控制台，默认绑定 `127.0.0.1`，包含 loopback Host 校验。
- S01 多轮变异矩阵、分类筛选、关键词搜索、M012 行为见证和逐项证据读取。
- Markdown/JSON 验收报告导出。
- Manifest 静态预检 CLI/API 与未变异基线 T0/T1 运行预检 CLI/API。
- verify/repair 超时、损坏结果 JSON、坏 JUnit XML、基线预检失败和缺失证据的落盘状态、日志路径与 Web 展示。
- `pyproject.toml`、`oracleguard` 与 `oracleguard-agent` console scripts、Windows 启动脚本和 GitHub Actions CI 配置。
- `eval/agent_eval_cases.json` 与 Eval Manifest 结构测试。
- 产品、PRD、交互设计、方案对比、Agent 架构、AI Eval、验收标准、简历证据、质量报告和最终验收报告。

### Changed

- Core release self-check 固定为 6 个冻结 Core 测试文件、65 项测试；Agent/Web/Eval 等新增测试由全量 `pytest tests` 执行。
- `RunResult` 和逐项结果增加 `junit_error`，用于暴露 XML 解析异常；异常仍不会被计为 KILLED。
- `verify_cmd` 在基线预检失败时写出 `run_manifest.json` 并返回退出码 2。
- README、项目状态和任务台账同步到当前 RC。

### Verified locally

- 全量测试：100 项通过。
- `oracle_guard check`：`INTEGRITY OK checked 44`。
- `oracle_guard self-check`：`VERIFIED`，Core 65 项。
- S01：初始 `REGRESSION`，Lost `[M012]`，Gained `[M006,M007,M008,M009]`；授权修复轮无 Lost。
- 现有虚拟环境 editable install 与 `oracleguard --help`、`oracleguard-agent --help` 通过。

### Not included in this RC

- 未 push、未创建 GitHub Release、未公网部署。
- 未进行批量付费模型 Eval 或跨模型成功率统计。
- 未完成任务取消/中断恢复、通用任意文件修复表单、浏览器视觉 E2E 和全新机器安装计时。
- ShippingCalc 数字为历史归档实验，本轮未重新执行完整矩阵。

## 3.3

Bound release checks to frozen inputs and actual test collection. Added safety contracts, directed-fault evidence, pytest call-phase exception evidence and independent S01 certificate verification. The archived release passed 65 tests and its directed suite detected 11/11 challenges. The v3.2 independent audit found 8/11 under a different test protocol. Documented the ShippingCalc external replication and its findings. The 3.3 release keeps the verification algorithm intact.

## 3.2 and earlier

The independent v3.2 audit reproduced a non-assertion failure counted as a kill and uncovered gaps involving preflight and anomaly handling. Earlier revisions introduced version-bound manifests, comparison on a common fixed program, offline search replay, label review and S01.
