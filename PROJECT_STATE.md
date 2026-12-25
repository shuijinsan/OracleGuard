# OracleGuard Agent · 项目状态

> 最后更新：2026-12-25 晚  
> 当前阶段：**M1 只读诊断闭环已跑通并完成 DeepSeek 真实联调；等待确认进入 M2 授权修复复验**  
> 分支：`agent-mvp`  
> 工作仓库：`projects/PRJ-01_OracleGuard/OracleGuard-github-audit`

## 1. 恢复上下文

- 远端：`https://github.com/shuijinsan/OracleGuard.git`
- 公开仓库：`https://github.com/shuijinsan/OracleGuard`
- 默认分支：`main`；审计基线 HEAD：`7e7ffb5`；标签：`v3.3`
- 许可证：MIT；GitHub Release：暂无（只有 Git tag）
- 原始材料：`../OracleGuard-3.3.zip` 解压副本与 `../../OracleGuard-main.zip` 均保留；GitHub 克隆的 `oracle_guard/`、`tests/`、`mutants/` 与 3.3 压缩包内容哈希一致。
- 本地 `.venv`：Python 3.13.16、pytest 8.3.4。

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
 | AWAITING_REPAIR_AUTHORIZATION      # exit 1 / REGRESSION（M1 只生成工单）
 | NEEDS_HUMAN                        # exit 2 / INCONCLUSIVE / 契约问题
 | FAILED                             # 超时、缺结果、IO/配置异常
```

M1 不自动改代码、不自动修复、不更新冻结变异集。

## 5. 下一步 M2 候选

1. 修复授权记录：允许修改的测试文件、任务 ID、Lost IDs、轮数和授权来源。
2. 授权补丁应用或交给 Codex 修复，并在同一 manifest/冻结范围复验。
3. 合法业务删除审批：保留原 REGRESSION 证据，批准后生成新版本 manifest/验证范围。
4. 增加任务恢复命令：按 `task_id` 读取 `task.json/events.jsonl` 继续。
5. 若本人提供 DeepSeek Key，先做一次真实 API 联调并记录模型版本、Token、延迟和失败案例。

## 6. 发布前仍未完成

- Agent Eval A–G 数据集与 Manual/Workflow/Agent 对照实验。
- Codex Skill/MCP/Hook 或 GitHub Actions 真实集成。
- 中英文 README 总入口、架构图、PRD、技术设计、安全边界、CHANGELOG、面试问答。
- GitHub Push、Release 和公开仓库敏感信息扫描；发布需本人单独授权。

## 7. 关键约束

- Agent 只能解释和调用受控工具；Core 负责最终验收判定。
- 不得让修复模型修改 M、expected IDs、P、比较规则或冻结哈希。
- 仓库代码、注释、测试输出和模型输出均视为不可信数据。
- 当前执行隔离是临时目录/最小环境变量，不是容器沙箱。
- 考试窗口 1/5–1/8 的开发强度仍需本人确认；未确认前不扩大功能范围。
