# M2 授权修复与复验快速开始

M2 在 M1 诊断后增加一个显式授权修复入口。它不会修改原始 T1，也不会修改 P、T0、冻结变异集或 expected IDs；修复候选、diff、授权记录、派生 manifest 和 Core 输出都保存在任务目录。

## 1. 环境变量

```powershell
cd C:\Users\mijj5\Downloads\WINTER2027\projects\PRJ-01_OracleGuard\OracleGuard-github-audit
$env:PYTHONPATH = (Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
```

## 2. 先跑诊断

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --provider deterministic
```

记录输出中的 `task_dir`。如果使用 DeepSeek，把 `deterministic` 换成 `deepseek`。

## 3. 授权修复并复验

S01 已提供受控修复候选：恢复两个二元列表参数用例，同时保留新增语义用例。

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent repair `
  --task-dir agent_runs\<task_id> `
  --repaired-file fixtures\repairs\S01_M012_repaired_candidate.py `
  --authorized-by local-user `
  --authorization-note "恢复被删除的二元列表测试" `
  --authorize-repair
```

`--authorize-repair` 不能省略；`--authorized-by` 用于记录授权来源。

## 4. 成功输出

真实 S01 第 1 轮结果：

```text
status: REPAIR_VERIFIED
core_exit_code: 0
core_decision: NO_OBSERVED_REGRESSION
lost: []
mutation_score.t0: 0.6363636363636364
mutation_score.t1: 1.0
```

产物位置：

```text
agent_runs\<task_id>\repairs\round_1\
├── authorization.json
├── candidate_test.py
├── repair.diff
├── repair_manifest.json
├── repair_result.json
├── repair_summary.md
└── verify\
    ├── verify_result.json
    ├── evidence\
    └── ...
```

## 5. 边界

- 修复候选只允许替换原 manifest 中的 T1 测试文件；其他路径和哈希保持绑定。
- 若仍有 Lost 且未超过修复轮次，任务回到 `AWAITING_REPAIR_AUTHORIZATION`，可再次授权下一轮。
- 若业务上确实允许删除对应契约，不能通过偷偷改变异集或 expected IDs 变绿；应走独立的契约变更审批和新版本 manifest。
- 当前授权记录是本地审计留痕，不是登录认证、电子签名或多人审批系统。
