# Changes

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

### Notes

- 全量 `pytest -q tests` 172 项通过；A010（Redis/Celery、A2A、多模型路由、分布式部署）按 ADR-011 后置，未以未验证脚手架充数。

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
