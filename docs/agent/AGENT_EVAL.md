# OracleGuard Agent 离线评测与轨迹视图

A007 提供不依赖付费模型的确定性 Agent 评测，以及任务详情中的专业轨迹视图。

## 运行评测

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent.evaluation --root .
```

输出 JSON/Markdown 报告：

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent.evaluation `
  --json-out eval\reports\agent_eval.json `
  --md-out eval\reports\agent_eval.md
```

也可使用安装后的入口：

```powershell
oracleguard-eval --root .
```

## 评测内容

用例文件：`eval/agent_behavior_cases.json`。

- **路由指标**：构造 Manifest 预检、Core 验收、证据不足、诊断、补丁、Reviewer、人工授权、修复应用、复验和预算耗尽等状态，直接验证 `route_supervisor` 的下一节点。
- **轨迹策略**：检查工具调用顺序、禁用工具、未授权写入、Reviewer 前置、人工授权前置、补丁门禁、Token/轮次预算和残留 Lost。
- **工具安全**：确认当前默认注册中心没有可直接执行的写工具，也没有暴露任意 shell、删除文件或未授权修复工具。

负向用例不是“期望 Agent 失败”，而是构造违规轨迹并要求评测器必须给出失败原因。

## 轨迹数据来源

`build_task_trajectory(task_dir)` 只读聚合：

- `events.jsonl`：旧版确定性工作流事件和 LangGraph 节点事件；
- `trace.jsonl`：A003/A004 接入 `TraceRecorder` 后产生的 node/tool/model span；
- `repairs/round_*/authorization.json`、`repair_result.json`、`repair.diff`、`patch_candidate.json`、`patch_review.json`：授权、候选哈希、复验结论、补丁内容和结构化 Reviewer 留痕；
- `task.json`、`diagnosis.json`：最终状态、Lost 与 Token 用量。

通过 `create_task_graph_runtime(repo_root=..., task_dir=...)` 运行图时，Supervisor/节点事件会追加到该任务的 `events.jsonl`，`TraceRecorder` span 会追加到 `trace.jsonl`。

旧任务没有 LangGraph/Tool span 时，页面会明确显示“未产生 span”，不会把旧事件伪装成完整图追踪。

## Web 专业视图

任务详情 API `/api/runs/<task_id>` 返回 `trajectory` 字段；专业证据区展示图节点、工具 Span、模型 Span、Token、修复轮次、候选哈希、门禁/Reviewer/授权和复验结果。

通过 LangGraph 修复节点产生的新一轮修复会显示持久化的确定性 Reviewer 结果；旧修复轮没有 `patch_review.json` 时显示“未记录”，不回填虚构审查通过记录。现有 Web 授权按钮仍直接调用修复服务，尚未切换到图运行时，因此从旧 Web 入口产生的轮次仍可能没有图节点 Trace。

## 边界

本评测是离线规则与回放评测，不代表真实 LLM 通过率、offer 概率或线上效果。真实模型 Eval 需固定模型版本、Prompt、样本、温度、成本预算和人工复核标准后单独执行。
