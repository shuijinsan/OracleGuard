# OracleGuard Agent 产品需求文档（当前实现版）

> 本文描述 `agent-mvp` 分支已实现能力与后续版本计划，规划项单独标注。

## 1. 核心用户流程

```text
选择/输入 Manifest
  → 哈希与冻结绑定校验
  → 未变异基线 T0/T1 试跑（可选但推荐）
  → Core 完整变异验收
  → Lost/Gained/Retained/Invalid 矩阵
  → 查看行为见证与 pytest 证据
  → 人工授权修复
  → 派生 Manifest 并同范围复验
  → 多轮结果对比
  → 导出 Markdown/JSON 报告
```

## 2. 功能需求与状态

| 模块 | 当前能力 | 状态 |
|---|---|---|
| 诊断任务 | 创建任务、读取 Git 上下文、调用 Core verify、保存诊断和事件 | 已实现 |
| 模型解释 | 离线确定性解释；DeepSeek OpenAI 兼容 Tool Calling；失败降级 | 已实现 |
| 修复授权 | 授权人、说明、diff、候选哈希、授权 JSON、修复轮预算 | 已实现 |
| 同范围复验 | 派生 Manifest 只替换 T1，保持 baseline/T0/mutants/expected IDs | 已实现 |
| Web 控制台 | 任务列表、详情、矩阵、证据、授权修复、报告下载 | 已实现 |
| 静态预检 | Manifest 路径、字节哈希、函数哈希、T0/T1、变异绑定 | 已实现 |
| 运行预检 | 未变异基线上真实运行 T0/T1，返回测试数/错误/stderr | 已实现 |
| 异常闭环 | 超时、坏结果 JSON、基线预检失败、坏 JUnit XML、日志和事件 | 部分实现 |
| 报告导出 | Markdown/JSON，读取已落盘证据，不重新计算 Core 结论 | 已实现 |
| 通用文件表单 | 任意选择 baseline/T0/T1/mutants/aux 和高级参数 | 未实现 |
| 实时进度 | 当前为同步请求与完成后刷新，无 SSE/WebSocket 进度流 | 未实现 |
| 任务取消/恢复 | 无取消按钮、无中断后从轮次恢复 | 未实现 |
| 多项目/多仓库 | 当前以启动时仓库根目录为边界 | 未实现 |
| 公网访问/Token | 仅 loopback Host 校验，无登录和可选 Token | 未实现，禁止直接公网暴露 |

## 3. 主要 HTTP API

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/runs` | 任务摘要列表 |
| GET | `/api/runs/{task_id}` | 任务、诊断、轮次、事件、日志、矩阵和 Core 结果 |
| POST | `/api/preflight` | Manifest 静态完整性校验 |
| POST | `/api/runtime-preflight` | 未变异基线 T0/T1 运行预检 |
| POST | `/api/diagnose` | 创建并执行诊断任务 |
| POST | `/api/runs/{task_id}/repair` | 授权修复并复验 |
| GET | `/api/runs/{task_id}/evidence/{mutant_id}?matrix=initial|round_n` | 单项证据 |
| GET | `/api/runs/{task_id}/report?format=md|json` | 导出报告 |

所有任务 ID 使用白名单正则，文件读取限制在仓库/任务目录内；Host 仅允许 loopback。

## 4. 状态机

```text
CREATED
  → COLLECTING_GIT
  → VERIFYING
  → ANALYZING_EVIDENCE
  → AWAITING_REPAIR_AUTHORIZATION
  → REPAIR_RUNNING
      ├─ REPAIR_VERIFIED
      ├─ AWAITING_REPAIR_AUTHORIZATION
      ├─ REPAIR_BUDGET_EXHAUSTED
      ├─ NEEDS_HUMAN
      └─ FAILED
  → COMPLETED / NEEDS_HUMAN / FAILED
```

Core 退出码：`0` 无观察到回归；`1` 确认回归；`2` 证据不足或输入无效。Agent 状态不覆盖 Core 决策。

## 5. 输入与输出

### 输入

- 版本化 verification manifest；
- 可选维护请求、模型提供方、超时和修复授权信息；
- 受控修复候选测试文件。

### 任务目录输出

```text
agent_runs/<task_id>/
  task.json
  events.jsonl
  diagnosis.json
  summary.md
  repair_task.md
  verify.stdout.log / verify.stderr.log
  core/verify_result.json 或 core/run_manifest.json
  core/evidence/<MID>_<side>/result.json
  repairs/round_n/
    authorization.json
    repair.diff
    repair_manifest.json
    candidate_test.py
    repair_result.json
    repair_summary.md
    verify/
```

## 6. 非功能需求

- **可复现**：固定 Python 依赖、冻结样本和 Manifest 哈希。
- **可审计**：模型输出、授权、Core 原始结果和日志分离保存。
- **易启动**：纯 Python 标准库 Web 服务，无 Node 构建和外部数据库。
- **本地优先**：默认绑定 `127.0.0.1`，密钥只从环境变量或未提交 `.env` 读取。
- **可测试**：Core 冻结测试与 Agent 新增测试分离，全量 pytest 统一执行。

## 7. 设计红线

以下规则由 Core 与授权层强制，作为验收契约：

- 冻结变异集、expected IDs、P、T0 和比较规则由 Core 持有。
- Gained 单独记录，Lost 独立成项。
- 超时、异常、坏 XML、缺失结果进入 `ERROR/TIMEOUT/INCONCLUSIVE` 待核对区。
- 外部模型调用、push、Release、公网部署和删除文件均走显式授权。
- 用户访谈、上线指标、客户合同和商业收益数据以真实材料为准。
