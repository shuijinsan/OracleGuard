# OracleGuard Agent M1 快速启动

M1 是一个**只读诊断闭环**：调用 OracleGuard Core 完成真实验证，读取 Lost 证据，生成诊断摘要和修复工单。它还不会自动修改代码，也不会批准契约变更。

## 1. 安装

```powershell
cd C:\Users\mijj5\Downloads\WINTER2027\projects\PRJ-01_OracleGuard\OracleGuard-github-audit
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. 离线确定性诊断（无需模型 Key）

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"

.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --request "AI 修改 natural_list 测试后，验证原有检测能力是否退化" `
  --provider deterministic
```

最近一次真实样例：

- Task：`og_20261225T084324Z`
- Agent 状态：`AWAITING_REPAIR_AUTHORIZATION`
- Core：`REGRESSION`，退出码 1
- Lost：`M012`
- 产物目录：`agent_runs/og_20261225T084324Z/`

产物包括：

```text
task.json          # 任务状态、预算、Core 退出码
events.jsonl       # 状态流转事件
diagnosis.json     # 结构化诊断、Git 上下文、证据和模型用量
summary.md         # 人读摘要
repair_task.md     # 授权修复工单
core/              # OracleGuard 原始 verify 输出与证据
```

Agent CLI 默认把“Agent 是否成功执行”和“Core 是否发现回归”分开：诊断成功时 CLI 为 0，Core 的 1/2 记录在 JSON 和 `task.json`。若 CI 需要透传 Core 退出码，加 `--propagate-core-exit`。

## 3. 接入 DeepSeek

DeepSeek 提供 OpenAI 兼容的 Chat Completions 与 Tool Calling 接口。M1 只允许模型调用只读证据工具和提交结构化诊断，不能改写 Core 判定。

在仓库根目录复制环境变量模板：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```env
DEEPSEEK_API_KEY=你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

然后运行：

```powershell
.\.venv\Scripts\python.exe -m oracle_guard.agent diagnose `
  --manifest results\verification_manifests\S01_natural_list.json `
  --provider deepseek
```

说明：

- `.env` 只在本机读取，已被 `.gitignore` 忽略；不要把 Key 发到聊天、截图或提交到 Git。
- 如果账号当前可用模型 ID 与默认值不同，设置 `DEEPSEEK_MODEL` 为控制台/官方文档给出的模型 ID。
- 模型超时、限流、JSON 或工具参数错误不会破坏 Core 原始结果；系统会降级为离线规则解释，并在 `diagnosis.json` 的 `explanation.fallback_reason` 记录原因。
- 未配置 `DEEPSEEK_API_KEY` 且显式选择 `deepseek` 时，CLI 返回配置错误，不会发起验证或模型请求。

## 4. 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
```

M1 新增测试覆盖：路径穿越防护、Lost 证据解析、任务状态落盘、修复工单生成、DeepSeek 工具循环、模型失败降级和 `.env` 读取。

## 5. M1 边界

尚未实现：

- 自动应用测试修复并使用同一范围复验（M2）；
- 业务契约删除的人工审批状态机和新版本 manifest（M2）；
- Git Diff 语义分析与维护意图分类（M3）；
- Agent Eval 七类场景和 Manual/Workflow/Agent 对照（M3）；
- Codex Skill/MCP/Hook、GitHub Actions 和正式 Release（M4）。
