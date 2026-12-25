# OracleGuard 浏览器 E2E

`ux_walkthrough.py` 使用 Playwright 驱动本机 Microsoft Edge，对真实本地服务执行内部启发式走查。它会现场调用预检、Core 验收和授权修复接口；请在可运行 S01 验收的仓库环境中执行。

## 运行

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
$env:PYTHONPATH=(Get-Location).Path
.\.venv\Scripts\python.exe e2e\ux_walkthrough.py
```

脚本通过 `channel="msedge"` 使用系统 Edge，不额外下载 Chromium。

快速复用已修复任务验证页面交互（不创建新验收任务）：

```powershell
$env:UX_SKIP_RUN="1"
.\.venv\Scripts\python.exe e2e\ux_walkthrough.py
```

## 产物

- `docs/agent/UX_E2E_REPORT.md`：按模拟用户任务 A/B/C 列出检查结果。
- `docs/agent/ux_e2e_result.json`：结构化结果、控制台错误和任务 ID。
- `docs/agent/screenshots/`：桌面、平板和手机截图。

该验证属于本机自动化启发式评估，不代表真实用户访谈或生产环境使用率。
