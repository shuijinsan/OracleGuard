# OracleGuard 最终验收报告

- 日期：2026-12-25
- 分支：`agent-mvp`
- 版本候选：`3.4.0rc1`
- 验收范围：Core 可靠性、Agent 工作流、本地 Web、报告与矩阵、预检和失败证据、Eval 清单、工程打包、产品/求职文档
- 结论：**本地 Release Candidate 验收通过，可用于演示和作品集展示；不构成公网发布、生产上线或批量模型 Eval 结论。**

## 1. 最终验证结果

| 验收项 | 命令/证据 | 实际结果 |
|---|---|---|
| 全量自动化测试 | `python -m pytest -q tests` | 退出码 0；进度共 100 项测试全部通过 |
| 冻结输入完整性 | `python -m oracle_guard check` | `INTEGRITY OK checked 44` |
| Core 发布自检 | `python -m oracle_guard self-check --out assurance/final_acceptance_selfcheck_rc` | `VERIFIED`；冻结 Core 65 项；S01 证据一致 |
| S01 静态 Manifest | `check-manifest results/verification_manifests/S01_natural_list.json` | 此前已验证通过；本轮运行预检再次完成 30 项绑定检查 |
| S01 运行预检 | `preflight-manifest ...S01_natural_list.json` | `ok=true`；T0 8 tests、T1 10 tests；failures/errors/skipped 均为 0 |
| 可编辑安装 | `pip install -e . --no-deps` | 现有 `.venv` 安装 `oracleguard 3.4.0rc1` 成功 |
| CLI 入口 | `oracleguard --help`、`oracleguard-agent --help` | 两个 console script 均可启动并列出命令 |
| 真实修复任务 | `agent_runs/og_20261225T103416Z/` | 初始 Lost `[M012]`；授权修复第 1 轮 `NO_OBSERVED_REGRESSION`，Lost 为空 |
| DeepSeek 联调归档 | `og_20261225T091509Z`、`og_20261225T091546Z` | 模型调用成功；M2 任务 `REPAIR_VERIFIED`；本轮未新增付费调用 |

Core self-check 中的 S01 结果：

```json
{
  "lost": ["M012"],
  "gained": ["M006", "M007", "M008", "M009"],
  "retained": ["M010", "M011", "M013", "M014", "M015", "M016"],
  "mutation_score": {"t0": 0.6363636363636364, "t1": 0.9090909090909091},
  "decision": "REGRESSION"
}
```

## 2. 已交付能力

### Core 与可靠性

- 保持“Gained 不抵消 Lost”的确定性判定。
- Manifest 字节哈希、函数哈希、路径、变异绑定和 expected IDs 校验。
- T0/T1 未变异基线运行预检。
- 超时、坏结果 JSON、坏 JUnit XML、缺失结果、基线预检失败和 `INCONCLUSIVE` 证据链。
- Core 65 项发布自检与 Agent/Web/Eval 全量测试范围分离。

### Agent 与修复闭环

- 诊断任务、Git 只读上下文、事件流、诊断 JSON/Markdown 和修复工单。
- 离线解释与 DeepSeek OpenAI 兼容 Tool Calling；模型异常不改变 Core 判定。
- 显式授权修复、授权记录、diff、候选隔离、派生 Manifest、同范围复验、轮次日志和修复摘要。
- 修复预算和失败轮状态落盘。

### Web 与报告

- 本地 loopback Web 控制台和 HTTP JSON API。
- 任务列表/详情、S01 多轮矩阵、分类筛选、关键词搜索、M012 证据卡。
- 静态预检、运行预检、失败日志、INCONCLUSIVE 面板和修复轮展示。
- Markdown/JSON 验收报告下载。
- Windows `setup.bat`、`start_dashboard.bat`、`run_demo.bat`。

### Eval 与文档

- `eval/agent_eval_cases.json`：E001–E011 离线回归/追溯场景。
- `tests/test_agent_eval_manifest.py`：Eval 清单结构和测试映射校验。
- 产品文档：`PRODUCT.md`、`PRD.md`、`PRODUCT_DESIGN.md`、`SOLUTION_COMPARISON.md`、`AGENT_DESIGN.md`。
- 验收与求职文档：`ACCEPTANCE_CRITERIA.md`、`RESUME_EVIDENCE.md`、`QUALITY_REPORT.md`、本报告。
- Bad Case：`docs/agent/BAD_CASES.md`。
- README 中英文、`CHANGELOG.md`、`TASKS.md`、`PROJECT_STATE.md` 已同步。

### 工程化

- `pyproject.toml` 与 console scripts。
- `.github/workflows/ci.yml`（Windows/Python 3.13：安装、check、全量测试、self-check）。
- `.gitignore` 继续排除 `.env`、`agent_runs/`、`assurance/`、缓存和本地虚拟环境。

## 3. 明确未完成或仅部分完成

以下事项不能在对外介绍中说成“已完成”：

1. **浏览器视觉 E2E/截图未完成**：现有 Web 测试是真实 HTTP 服务和 API/HTML 路由测试，不是 Playwright 视觉走查。
2. **全新虚拟环境安装未验证**：本轮只在现有 `.venv` 做 editable install；未在新环境联网安装全部依赖并计时。
3. **任务取消、中断恢复、失败轮重试未实现**。
4. **通用修复工作台未完成**：当前修复主路径绑定 S01 受控候选，不支持任意文件选择、任意 patch 预览和影响范围勾选。
5. **多页面信息架构、实时进度、结果排序、响应式/无障碍走查未完成**。
6. **统一 Agent 工具注册表和通用 JSON 门禁未完成**。
7. **批量模型 Eval 未执行**：没有跨模型成功率、平均成本、延迟或统计显著性结论；`95%` 不能解释为 offer/通过率。
8. **ShippingCalc 未在本轮重跑**：17→14、48/48、42/42、100% 覆盖和 34 次复核均为仓库历史归档结论。
9. **远程发布未执行**：未 push、未创建 GitHub Release、未公网部署；CI 文件尚未经过 GitHub Actions 实际运行。
10. **本人闭卷掌握仍需练习**：助手编码和自动化测试通过不代表用户已独立实现或可无提示回答。

## 4. 安全与数据口径

- Web 仅监听本机 loopback，并校验 Host；没有公网身份认证。
- 修复写操作要求显式授权人和授权参数；未授权不创建修复轮。
- 路径访问限制在仓库或任务目录，任务 ID/MID 使用白名单。
- 真实 API Key 只从环境变量或未提交 `.env` 读取；本轮未输出、提交或展示密钥。
- `agent_runs/` 与 `assurance/` 是本地证据目录，默认不进入 Git。
- 当前子进程隔离不是容器/虚拟机安全沙箱，不应直接运行未审计第三方代码。
- 未伪造用户访谈、上线、增长、客户合同、商业收益或招聘结果。

## 5. 建议演示顺序

1. `oracleguard check` 与 self-check 证书，说明 Core 输入被冻结。
2. Web 中先做“哈希校验”和“基线试跑”。
3. 创建离线诊断，展示 S01 `REGRESSION` 与 M012。
4. 打开 M012 证据卡，说明“分数上升但 Lost 不被 Gained 抵消”。
5. 授权修复并切换轮次，展示同范围复验和空 Lost。
6. 导出 Markdown/JSON 报告，展示授权、diff、日志和证据路径。
7. 主动说明异常状态、未完成项和“受控样本/历史归档”边界。

## 6. 发布建议

作为本地求职作品集，当前 RC 可以提交并演示。若要公开 push 或创建 Release，建议先完成：

- 全新虚拟环境安装记录；
- 浏览器核心路径截图或 Playwright E2E；
- 最终 Git 变更审查，确认无密钥、绝对路径隐私和大体积证据文件；
- 本人授权后再 push、观察 CI、打 tag 和创建 Release。

远程写操作、公网部署和批量模型调用均等待本人单独授权。
