# Changes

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
