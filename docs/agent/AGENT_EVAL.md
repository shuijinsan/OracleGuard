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

通过 LangGraph 修复节点产生的新一轮修复会显示持久化的确定性 Reviewer 结果；旧修复轮没有 `patch_review.json` 时显示“未记录”，不回填虚构审查通过记录。

Web 授权修复入口（`POST /api/tasks/<task_id>/repair`）已切换到图运行时：请求先经补丁门禁与确定性 Reviewer，再在任务目录内 `graph_checkpoints.sqlite` 上 `invoke()` 或 `resume(APPROVED)`，因此新入口产生的轮次一定带有图节点 span、图事件和 Reviewer 留痕。HTTP 响应新增 `graph` 块（`final_status`、`repair_applied`、`repair_round`、`staged_repair_file`、`checkpoint`、`trace`）。以下两类请求会被拒绝且不产生修复目录：候选未过门禁/Reviewer；checkpoint 已有待审批候选但哈希不一致，或任务已进入硬终态。

真实端到端证据：`e2e/web_repair_graph_smoke.py` 用 HTTP 跑一次诊断和一次授权修复（各启动一次真实 Core 子进程），10/10 检查覆盖状态、Lost 清空、`graph.final_status`、5 条图 span、图事件、`patch_review.json` 与 `graph_checkpoints.sqlite`；本轮真实任务 `og_20261226T080619Z`。

## 知识检索对照（A008 slice 3）

`python -m oracle_guard.agent.knowledge --root . --compare`（可选 `--top-k`、`--min-evidence`）对同一批用例比较三种模式：`none` 为不检索基线，`keyword` 为 BM25，`hybrid` 额外加变异体编号、文件名、证据等级的结构化加权。指标是 recall@k、MRR、命中率与未命中用例清单。

当前实测（10 条人工种子知识 `eval/knowledge_seed.jsonl`、10 个人工用例 `eval/retrieval_cases.json`、k=3、门槛 `VERIFIED`）：

| 模式 | recall@3 | MRR | 命中率 |
|---|---|---|---|
| 无检索 | 0.000 | 0.000 | 0.000 |
| 关键词 BM25 | 0.900 | 0.850 | 0.900 |
| 混合 | 0.900 | 0.850 | 0.900 |

唯一未命中用例 C009 的目标记录只有 `OBSERVED` 证据，把门槛放宽到 `OBSERVED` 后 keyword/hybrid 均升到 1.000——这说明证据门槛真实生效，而不是排序失效。该结果同时说明：此规模下关键词检索已饱和，没有证据支持引入向量检索；用例集很小，只用于相对比较，不能当作模型效果或业务收益。

## 评测工作台（A009 slice 3）

仪表盘“Agent 评测”页（截图 `docs/agent/screenshots/15-eval-workbench.png`）把上面的离线评测搬到网页：选择 `eval/agent_behavior_cases.json` 后点击“运行离线评测”，后端 `POST /api/eval/run` 调用同一个 `run_offline_eval`，返回路由、轨迹策略、工具安全三项指标和逐条用例的期望与实际。

- 接口：`GET /api/eval/cases`（列出带 `route_cases`/`trajectory_cases` 的用例文件）、`POST /api/eval/run`（可选 `case_path`，越界或非 `.json` 返回 400）。
- 当前基线：路由 15/15、轨迹策略 6/6、工具安全通过，共 21 条用例；两次连续运行结果完全一致（`tests/test_agent_web_eval.py::test_eval_run_is_deterministic`）。
- 页面同时显示证据边界文案：这是规则与契约层面的回归门禁，不是大模型 benchmark，也不能据此推断线上成功率。
- 浏览器验证：`python e2e/eval_workbench_walkthrough.py`（本机 Edge headless）8/8 通过，覆盖页面打开、用例文件加载、真实运行、指标渲染、21 行用例表、零失败、截图与控制台无错误。

## 真实模型链路（2026-12-26）

离线评测证明的是规则与合同，不证明模型能用。本轮补了一次真实模型证据，只覆盖单任务，不是批量 benchmark。

配置：`.env` 中 `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL=https://api.deepseek.com` / `DEEPSEEK_MODEL=deepseek-chat`，CLI 通过 `load_repo_dotenv(repo_root)` 加载；实际响应 `model=deepseek-flash`。

| 阶段 | 命令要点 | 实测 | 结果 |
|---|---|---|---|
| 诊断（预算 1） | `diagnose --provider deepseek --max-model-calls 1` | `model_status=fallback`、`calls=0` | 预算内来不及“先调工具再 submit”，落回确定性解释 |
| 诊断（预算 4） | `--max-model-calls 4 --max-tool-calls 4` | `calls=2`、`prompt 2679 / completion 740 / total 3419` | `model_status=ok`，正确指出 M012 由 KILLED→SURVIVED，gained 不能抵消 |
| 模型补丁（失败 1） | `ModelPatchGenerator`，`max_tokens=8192` | 输出被截断 `Unterminated string` | 门禁拒绝，终态 `NEEDS_HUMAN` |
| 模型补丁（失败 2） | 同上，`max_tokens=4096` | `evidence_refs must be a list`（模型给逗号串） | 门禁拒绝；改在解析层归一，不放宽校验 |
| 模型补丁（成功） | 同上 | `calls=1`、`total 1628` | 门禁通过 → Reviewer `approved=true`（仅 info `CORE_REVERIFY_REQUIRED`）→ 授权恢复 → 真实 Core `REPAIR_VERIFIED` |

干净单任务全链路 `og_20261226T090103Z`：真实诊断 2 次 / 3715 tokens（`t1=0.9091`、`lost=["M012"]`），真实模型补丁 1 次 / 1628 tokens，落盘 `repairs/round_1/` 9 个文件，`task.json` 状态 `REPAIR_VERIFIED`、`repair_round=1`。任务目录在 `agent_runs/`，被 `.gitignore` 忽略。

口径说明：

- 样本量是 1 个任务，只能说明“真实模型可以在这个受控链路里产出被门禁与 Core 接受的补丁”，不能推算成功率、平均轮次或线上效果。
- 两次失败样本原样保留，没有为了“好看”删除或放宽门禁。
- 只报 token：诊断 3.4–3.7k、补丁约 1.6k；`estimated_cost` 仍为 `None`，未接入价目表换算。
- 模型生成补丁当前只有 Python 入口 `run_model_repair_via_graph`，未暴露 HTTP/CLI 路由。

## 边界

本评测是离线规则与回放评测，不代表真实 LLM 通过率、offer 概率或线上效果。真实模型 Eval 需固定模型版本、Prompt、样本、温度、成本预算和人工复核标准后单独执行。
