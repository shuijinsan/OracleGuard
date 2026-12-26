# OracleGuard 只读 MCP Server

A006 提供基于 MCP 2.x stdio 的本地只读服务。MCP Client 可以读取仓库上下文、Manifest、任务状态、回归证据和验收报告；**不能**通过 MCP 应用补丁、删除文件、上传 Manifest、启动修复写入或触发授权修复。

## 启动

在仓库根目录执行：

```powershell
$env:ORACLEGUARD_REPO_ROOT = "C:\path\to\OracleGuard-github-audit"
.\.venv\Scripts\python.exe -m oracle_guard.mcp_server
```

也可以使用安装后的命令入口：

```powershell
oracleguard-mcp
```

未设置 `ORACLEGUARD_REPO_ROOT` 时，服务使用当前工作目录作为仓库根。

## 暴露能力

Tools：

- `inspect_repository`
- `list_verification_manifests`
- `list_repair_candidates`
- `check_manifest`
- `get_task_status`
- `get_regression_evidence`
- `export_acceptance_report`

Resources：

- `oracleguard://capabilities`：机器可读能力与写操作边界。
- `oracleguard://repair-policy`：补丁门禁、人工授权和同范围复验策略。

Prompts：

- `diagnose_regression(task_id, lost_ids)`：要求模型先读取 Core/任务证据，区分事实与假设，并明确静态审查不等于 Core 复验通过。

所有 Tool 调用复用 A003 `ToolRegistry`，MCP 侧 actor 固定为 `mcp-client`。Manifest 业务校验失败时，工具调用本身成功返回结构化报告，报告内 `ok=false`；路径穿越、任务不存在或参数错误才形成 MCP 工具级错误。

## MCP Client 配置示例

参考 `docs/agent/mcp-config.example.json`。将 `command` 和 `ORACLEGUARD_REPO_ROOT` 替换为本机绝对路径：

```json
{
  "mcpServers": {
    "oracleguard": {
      "command": "C:\\path\\to\\OracleGuard-github-audit\\.venv\\Scripts\\python.exe",
      "args": ["-m", "oracle_guard.mcp_server"],
      "cwd": "C:\\path\\to\\OracleGuard-github-audit",
      "env": {
        "ORACLEGUARD_REPO_ROOT": "C:\\path\\to\\OracleGuard-github-audit",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

## 安全边界

- 不暴露 `apply_authorized_repair`、补丁写入、文件删除、Manifest 上传或任意命令执行。
- `list_repair_candidates` 只列出候选文件，不复制、不应用、不复验。
- `check_manifest` 只做完整性校验；`export_acceptance_report` 只读取已有任务证据并生成报告文本。
- 真正修复仍需绑定任务、候选文件、原始哈希、授权人、授权说明和修复轮次，并在授权后执行同范围 Core 复验。
