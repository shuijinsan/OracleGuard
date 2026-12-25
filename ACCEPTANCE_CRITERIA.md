# OracleGuard 验收清单

> 验收日期基准：2026-12-25，分支 `agent-mvp`。以下命令均在仓库根目录 PowerShell 执行。

## 1. 环境与测试

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
.\.venv\Scripts\python.exe -m pytest -q tests
```

预期：全量通过。最新数字以 `PROJECT_STATE.md` 为准；本轮收口新增 Eval Manifest 测试后需重新执行确认。

```powershell
.\.venv\Scripts\python.exe -m oracle_guard check
```

预期：`INTEGRITY OK checked 44`。

```powershell
.\.venv\Scripts\python.exe -m oracle_guard self-check --out assurance\acceptance_selfcheck
```

预期：`status=VERIFIED`；证书位于被 `.gitignore` 忽略的 `assurance/acceptance_selfcheck/certificate.json`。

## 2. 安装与命令入口

```powershell
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
oracleguard --help
oracleguard-agent --help
```

预期：可编辑安装成功，提供 Core 与 Agent 命令入口。是否在全新虚拟环境联网安装全部依赖属于 T503，需单独记录。

## 3. 静态与运行预检

```powershell
.\.venv\Scripts\python.exe -m oracle_guard check-manifest results\verification_manifests\S01_natural_list.json
.\.venv\Scripts\python.exe -m oracle_guard preflight-manifest results\verification_manifests\S01_natural_list.json
```

预期：静态检查通过；运行预检 T0=8 tests、T1=10 tests，均在未变异基线上通过。

## 4. Web 核心路径

```powershell
.\start_dashboard.bat
# 或 .\.venv\Scripts\python.exe -m oracle_guard.agent serve --no-open
```

浏览器打开 `http://127.0.0.1:8765`，验收：

1. 点击“哈希校验”，显示 30 项绑定检查通过。
2. 点击“基线试跑”，显示 T0/T1 测试数。
3. 离线模式运行诊断，等待 Core 完成。
4. 矩阵中筛选 LOST，找到 M012，查看输入、正确/错误行为和 pytest 证据。
5. 在授权区填写授权人并点击“授权并复跑”。
6. 切换修复轮矩阵，确认 Lost 为空、M012 恢复检出。
7. 导出 Markdown/JSON 报告。
8. 打开不存在任务、错误 Manifest 或失败任务详情，确认有可读错误/空态，而不是页面崩溃。

当前浏览器视觉 E2E 截图未自动化；HTTP/服务层 E2E 由 `tests/test_agent_web.py` 覆盖。

## 5. CLI 一键 Demo

```powershell
.\run_demo.bat
# 或 .\.venv\Scripts\python.exe -m oracle_guard.agent demo --authorize-repair
```

预期：生成任务目录，初始 REGRESSION/Lost M012，授权修复后 `REPAIR_VERIFIED`。

## 6. 安全与授权

- 非 loopback Host 请求被拒绝。
- 任务 ID/MID 非法格式返回 4xx。
- 路径穿越不能读取仓库外文件。
- 未传 `authorize=true` 或授权人为空时不创建修复轮。
- `.env`、`agent_runs/`、`assurance/`、`*.log` 不进入 Git。
- 不修改 T0、baseline、mutants、expected IDs 和比较算法来消除 Lost。

## 7. 报告与证据

每个真实任务应能提供：

- `task.json`、`events.jsonl`；
- `diagnosis.json` 或失败状态；
- `core/verify_result.json` 或 `core/run_manifest.json`；
- 逐项 `evidence/<MID>_<side>/result.json`；
- 修复轮的授权、diff、派生 Manifest、复验结果和摘要；
- Markdown/JSON 导出。

## 8. 发布前待补项

- 远程发布：push、GitHub Release 与公网部署等待本人授权。
- 全新机器/全新虚拟环境联网安装记录与耗时。
- Playwright 浏览器截图 E2E、移动端与键盘可访问性走查。
- 任务取消、失败轮重试与中断恢复。
- 通用文件选择表单与实时事件流。
- 批量 DeepSeek Eval 记录（模型版本、Token、成本、失败样本）。
- ShippingCalc 本轮重跑记录；现有 17→14 等数字来自仓库归档。
