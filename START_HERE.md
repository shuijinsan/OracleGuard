# OracleGuard Agent · 快速开始与演示脚本

这是 OracleGuard Agent 的本地可展示版本。它把“变异测试验收 → 证据诊断 → 人工授权修复 → 同一冻结范围复验 → 审计留痕”串成完整闭环，并提供浏览器控制台。

## 1. 最快演示

### 方式 A：浏览器控制台（推荐展示）

在仓库根目录执行：

```powershell
.\start_dashboard.bat
```

或手动执行：

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
.\.venv\Scripts\python.exe -m oracle_guard.agent serve
```

浏览器会自动打开 <http://127.0.0.1:8765>。

页面操作：

1. 左侧保留默认 S01 manifest，选择“离线规则”；可先点击“哈希校验”确认 30 项绑定，再点击“基线试跑”确认 T0 8 项、T1 10 项在未变异基线上可运行，然后点击“运行诊断”。
2. 等待约 40–60 秒，在“错误样本对比矩阵”中按丢失/新增/保留筛选，点击 M012 查看输入、正确输出、错误输出和 pytest 证据。
3. 查看 Lost、Gained 和 Agent 解释；在“授权修复”区域填写授权人，点击“授权并复跑”。
4. 再等待约 40 秒，切换到“修复第 1 轮复验”矩阵，查看 `REPAIR_VERIFIED`、修复 diff、授权 JSON 和复验结果。
5. 在任务详情顶部点击“导出 Markdown 报告”或“导出 JSON 证据”，保存可复核验收材料。
6. 如果 Manifest 损坏、Core/修复复跑超时、基线预检失败、JUnit XML 损坏或结果文件不可读，详情页或对应修复轮会显示 `FAILED`/`INCONCLUSIVE` 原因、无效样本明细、日志折叠区和事件；这些信息来自 Core 与任务目录，不依赖模型解释。

控制台也会自动列出 `agent_runs/` 下已有任务，包括已经跑通的真实任务。服务只接受本机 loopback Host 请求，请勿直接暴露到公网。

### 方式 B：一条命令跑完 CLI Demo

```powershell
.\run_demo.bat
```

或：

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
.\.venv\Scripts\python.exe -m oracle_guard.agent demo --authorize-repair
```

最近一次真实 Demo 任务：`og_20261225T103416Z`，结果为 `REPAIR_VERIFIED`、Lost 为空。

## 2. 首次安装（仅新克隆环境需要）

要求 Windows + Python 3.13。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

然后运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
```

当前版本全量结果：`82 passed`；冻结 Core 发布自检为 65 项，Agent 与发布范围测试由全量测试套件执行。

## 3. 手动分步命令

### 诊断

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --provider deterministic
```

### 授权修复并复验

把 `<task_id>` 换成诊断输出中的任务 ID：

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent repair `
  --task-dir "agent_runs\<task_id>" `
  --repaired-file "fixtures\repairs\S01_M012_repaired_candidate.py" `
  --authorized-by local-user `
  --authorization-note "恢复被删除的二元列表测试" `
  --authorize-repair
```

## 4. DeepSeek 可选接入

不配置 Key 也能完整演示，离线规则会解释 M012 证据。需要真实模型时，在仓库根目录 `.env` 中填写：

```env
DEEPSEEK_API_KEY=你的 Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

不要把 Key 发到聊天、截图或提交到 Git。配置后在控制台选择 DeepSeek，或 CLI 使用 `--provider deepseek`。模型只生成解释和修复建议，不能改变 Core 的 Lost/Gained 判定。

## 5. 3 分钟展示话术

1. **先制造冲突**：S01 的变异分数从 `63.6%` 升到 `90.9%`，传统总分门禁会放行。
2. **展示 OracleGuard 的不同**：Core 发现 `M012` 从 T0 的 `KILLED` 退化为 T1 的 `SURVIVED`，因此给出 `REGRESSION`；新增杀死 M006–M009 不能抵消旧能力丢失。
3. **展示 Agent 证据化诊断**：Agent 读取 M012 两侧测试数、失败断言和 T1 删除的二元参数用例，生成中文摘要与修复工单。
4. **展示授权边界**：Agent 不直接覆盖原测试，而是要求显式授权，复制修复候选、生成 diff 和授权记录。
5. **展示同范围复验**：P、T0、冻结变异集、expected IDs 和依赖保持不变，只替换授权修复后的 T1 候选；复跑后 MS 达到 `100%`，Lost 为空，M012 恢复 `KILLED`。
6. **展示审计产物**：每个轮次都有 `authorization.json`、`repair.diff`、派生 `repair_manifest.json`、Core `verify_result.json`、JUnit/输出证据和摘要。

## 6. 代码地图

| 模块 | 作用 |
|---|---|
| `oracle_guard/agent/cli.py` | `diagnose`、`repair`、`demo`、`serve` 命令入口 |
| `oracle_guard/agent/agent_service.py` | 诊断状态机和产物编排 |
| `oracle_guard/agent/diagnosis_agent.py` | 离线解释与 DeepSeek Tool Calling |
| `oracle_guard/agent/repair_service.py` | 授权修复、派生 manifest、修复轮次和复验记录 |
| `oracle_guard/agent/web.py` | 本地控制台 HTTP API 与单页界面 |
| `oracle_guard/agent/demo_service.py` | 内置 S01 一键演示编排 |
| `fixtures/repairs/S01_M012_repaired_candidate.py` | S01 受控修复候选 |
| `tests/test_agent_m1.py` | M1 诊断闭环测试 |
| `tests/test_agent_m2.py` | M2 授权修复测试 |
| `tests/test_agent_web.py` | 控制台 API 测试 |

## 7. 当前边界

- 一键修复只内置支持 S01/M012；其他 Lost 场景生成修复工单，不伪装成通用自动修复。
- 授权记录是本地审计留痕，不是多人审批、电子签名或身份认证系统。
- 当前执行隔离依赖子进程和临时目录，不是容器沙箱。
- 未获得单独发布授权前，不执行 push、GitHub Release 或公开权限调整。
