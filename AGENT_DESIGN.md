# OracleGuard Agent 架构设计

## 1. 设计原则

1. **Core 权威，Agent 可解释但不能改判。** Lost/Gained/Retained、退出码和 `INCONCLUSIVE` 均来自确定性 Core。
2. **所有写操作有边界和证据。** 路径限制、授权记录、派生 Manifest、diff、日志和事件落盘。
3. **模型可替换、可降级。** 当前支持离线规则和 DeepSeek 兼容 Tool Calling；无 Key 或调用失败时使用规则解释。
4. **先复用 CLI/文件契约，不重写 Core。** Agent 通过 `python -m oracle_guard verify` 子进程和 JSON 产物集成。
5. **不绑定特定 Coding Agent。** 不接入 Codex；后续可通过 CLI、JSON、CI、Hook 或通用 MCP 工具接入其他系统。

## 2. 模块地图

```text
oracle_guard/
  integrity.py          Manifest 哈希、函数哈希和样本绑定
  preflight.py          静态校验 + 未变异基线 T0/T1 试跑
  runner.py             独立 pytest/JUnit 执行与状态分类
  compare.py            Lost/Gained/Retained/INCONCLUSIVE 判定
  verify_cmd.py         完整验收 CLI
  selfcheck.py          Core 冻结发布自检
  agent/
    cli.py              diagnose/repair/demo/serve 命令
    web.py              标准库 HTTP 服务和单页控制台
    agent_service.py    诊断状态机
    repair_service.py   授权修复、派生 Manifest、复验
    diagnosis_agent.py  离线解释与 DeepSeek Tool Calling
    guard_tools.py      Core 子进程、路径和证据适配
    matrix_service.py   多轮矩阵聚合
    report_service.py   Markdown/JSON 报告
    storage.py          JSON/JSONL 持久化
    contracts.py        Pydantic 状态、证据、预算和模型契约
```

## 3. 诊断时序

```text
Web/CLI
  → 创建 task_id、task.json、events.jsonl
  → 读取 Git 只读上下文
  → run_oracle_verify()
      → Core verify 子进程
      → verify_result.json / run_manifest.json / evidence/*
  → 收集 Lost 证据
  → DiagnosisAgent 生成解释和建议
  → diagnosis.json、summary.md、repair_task.md
  → 更新任务状态
```

若 verify 超时、结果 JSON 损坏或基线预检失败，任务进入 `FAILED` 或 `NEEDS_HUMAN`，并保留日志与事件。

## 4. 修复授权时序

```text
AWAITING_REPAIR_AUTHORIZATION
  → 校验授权开关、授权人、轮次和预算
  → 复制候选测试到 repairs/round_n/
  → 生成 unified diff
  → 写 authorization.json
  → 派生 repair_manifest.json（仅 T1 路径/哈希和血缘变化）
  → 执行同一 Core verify
  → 写 repair_result.json、repair_summary.md
  → REPAIR_VERIFIED / 下一轮授权 / BUDGET_EXHAUSTED / NEEDS_HUMAN / FAILED
```

修复 Manifest 明确记录 baseline、T0、mutants、expected IDs 不变。

## 5. 模型工具边界

当前诊断模型可请求的信息包括：

- Lost 列表和分数；
- 指定 MID 的 T0/T1 状态、测试数、失败断言；
- Git 只读上下文。

模型输出是解释、可能原因和修复建议，不直接修改：

- 变异代码与变异 Manifest；
- expected IDs；
- baseline/T0；
- Core 比较规则；
- 最终任务判定。

## 6. 预算、超时与失败处理

已有预算字段：verify 超时、Git 超时、最大模型调用、最大工具调用、最大修复轮数。

已实现：

- verify/repair 子进程超时；
- 修复轮最大次数；
- 模型调用次数上限由 DiagnosisAgent 循环控制；
- 失败状态、错误文本、日志路径和事件持久化。

尚未完整实现：

- 用户主动取消；
- 进程中断后从指定轮次恢复；
- 预算耗尽后的任务续跑；
- 统一工具注册表和所有工具的标准化 schema/事件。

## 7. 安全模型

- Web 仅接受 loopback Host，防止伪造 Host 的本地 DNS 重绑定访问。
- 任务 ID、MID 使用正则白名单；文件路径限制在仓库根或任务目录。
- `.env`、真实密钥、`agent_runs/`、`assurance/` 和日志不进入 Git。
- 当前执行隔离是临时目录、最小环境变量和子进程，不是容器/虚拟机安全沙箱。
- 公网部署前仍需 Token、CORS、速率限制、审计和部署安全评估。

## 8. 后续统一工具接口建议

T301/T302/T308 可收敛为无 Coding Agent 绑定的工具层：

```text
inspect_repository
inspect_changes
read_requirements
check_manifest
run_preflight
verify_acceptance
get_regression_evidence
generate_repair_feedback
apply_authorized_repair
run_self_check
export_report
```

每个工具应统一声明输入 JSON Schema、输出 JSON、超时、权限级别、错误类型、是否写文件和对应事件类型。当前这些能力分散在 `guard_tools.py`、`agent_service.py`、`repair_service.py`、`preflight.py` 和 `report_service.py` 中。
