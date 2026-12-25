# OracleGuard 产品化任务台账

更新时间：2026-12-25  
当前分支：`agent-mvp`  
当前基线：全量 **79 passed**；`oracle_guard check` 为 `INTEGRITY OK checked 44`；Core `self-check` 为 `VERIFIED`。

状态约定：`DONE` 有命令/文件/测试证据；`DOING` 正在执行；`TODO` 已确认待做；`BLOCKED` 依赖授权、密钥、外部环境或用户决策。

## 执行原则

1. 不修改冻结 Core 判定算法、baseline、T0、mutants、expected IDs 和历史实验数据，除非有独立设计记录与回归测试。
2. 助手编码、演示和测试通过不等于用户本人闭卷掌握；学习证据按 `LEARNING.md` 单独记录。
3. 不伪造用户访谈、上线、增长、合同、商业收益、真实模型通过率或 offer 结果。
4. 不接入 Codex；优先稳定 CLI、JSON、CI/Hook 和本地网页。
5. 远程 push、Release、公网部署、批量付费模型调用、删除用户文件必须另行授权。

## 阶段一：审计与质量基线

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T001 | P0 | 读取仓库结构、README、状态文档、Agent/Core/测试/配置 | 形成代码地图和机制核对结论 | DONE | `PROJECT_AUDIT.md` §3–§8 |
| T002 | P0 | 运行全量测试、完整性检查、发布自检 | 记录真实通过/失败原因 | DONE | 修复前 78 passed；check 44；self-check NOT_VERIFIED |
| T003 | P0 | 审计核心判定、执行器、完整性、修复授权和安全边界 | 标明正确机制、限制和风险 | DONE | `PROJECT_AUDIT.md` §4、§8 |
| T004 | P1 | 核对 S01 与 ShippingCalc 历史数据 | 区分本轮复跑与归档数据 | DONE | `PROJECT_AUDIT.md` §4.4–§4.5 |
| T005 | P0 | 建立审计报告和任务台账 | `PROJECT_AUDIT.md`、`TASKS.md` 落盘 | DONE | 本文件与 `PROJECT_AUDIT.md` |
| T006 | P0 | 修复 self-check 测试范围契约 | Core 65 项与 Agent 全量测试分离；自检 VERIFIED；范围防回归 | DONE | `oracle_guard/selfcheck.py`、`tests/test_release_scope.py`、`tests/selfcheck_inputs.json`；79 passed |

## 阶段二：P0 可靠性、安全与完整闭环

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T101 | P0 | 本地 Web 增加 loopback Host 校验；可选 token 留待公网部署前 | 非允许 Host 被拒；本机正常流程通过；补测试 | PARTIAL | 已完成 Host 校验：`web.py`、`test_loopback_host_validation_rejects_foreign_host`；token 未实现 |
| T102 | P0 | 报告导出 API/按钮 | 可导出 JSON/Markdown 验收报告，内容来自真实任务目录 | DONE | `report_service.py`、`GET /api/runs/<id>/report?format=md|json`、详情页按钮、3 项测试 |
| T103 | P0 | 通用 Manifest 校验与预检入口 | UI 可输入本地 Manifest，先展示路径/哈希/样本错误，再允许执行 | DONE | 静态校验：`POST /api/preflight`、`oracle_guard check-manifest`，S01 为 30 项/11 样本；运行预检：`oracle_guard preflight-manifest`、`POST /api/runtime-preflight` 和“基线试跑”按钮，在未变异基线上真实运行 T0/T1。完整 `verify` 仍会再次 fail-closed，新增 6 项测试 |
| T104 | P1 | 任务取消/超时/异常状态落盘 | 取消、Core 非零退出、超时、坏 XML、完整性异常均有用户可读状态和证据路径 | PARTIAL | 已覆盖：诊断/修复超时、结果 JSON 损坏、基线预检 `run_manifest.json` 回退、完整性失败、坏 JUnit XML 的 `junit_error`、excluded/missing 明细和 Web 提示；累计新增 9 项 Agent/Web 回归测试，全量 95 项通过。任务取消和失败轮重试/恢复待补 |
| T105 | P1 | 修复候选边界与授权确认 UI | 展示 diff、影响范围、授权人、派生 Manifest；未授权不写修复目录 | PARTIAL | M2 CLI/API 已实现，通用候选选择和确认交互待完善 |
| T106 | P1 | 增加打包与命令入口 | 干净虚拟环境可 `pip install -e .`，提供 `oracleguard` 命令或明确文档 | TODO | 新增 `pyproject.toml` |
| T107 | P1 | 增加 GitHub Actions CI | 推送/PR 自动运行全量测试和 Core self-check；不执行发布 | TODO | `.github/workflows/ci.yml` |

## 阶段三：网页产品体验

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T201 | P1 | 重构信息架构：首页、快速体验、工作台、任务中心、结果详情、实验、原理、文档 | 导航命名统一，四条核心路径可走通 | TODO | `web.py` 或静态资源目录 |
| T202 | P1 | S01 11 样本交互矩阵 | 用颜色/图标区分持续检出、新增、丢失、存活、异常；可点击查看证据；支持筛选/搜索和修复轮次切换 | DONE | `matrix_service.py`、`web.py`、`tests/test_agent_web.py`；真实任务 `og_20261225T103416Z` 初始 LOST=1/GAINED=4/RETAINED=6，修复轮 RETAINED=7 |
| T203 | P1 | M012 通俗详情卡 | 展示输入、正确行为、错误行为、T0/T1 结果、断言和判定依据 | DONE | 矩阵卡片展开显示 `witness_input`、`expected_original`、`expected_mutant` 和 pytest 证据 |
| T204 | P1 | 验收结果五层页面 | 结论→指标→逐项结果→技术证据→后续操作；支持筛选/搜索/排序 | TODO | 结果详情路由/组件 |
| T205 | P1 | 工作台表单与状态页 | 项目、基准、T0/T1、样本集、高级配置、校验反馈、执行进度、空/错/超时状态 | PARTIAL | 已有 Manifest/请求/模型选择、哈希校验、T0/T1 基线试跑、运行提示、错误 Toast、失败/不可判定详情；通用文件选择表单、实时进度和完整空态待补 |
| T206 | P2 | 响应式与可访问性走查 | 375/768/1440px 无关键阻断；键盘可达、标签完整、对比度达标 | TODO | 浏览器截图和问题清单 |
| T207 | P1 | Playwright/浏览器 E2E | 首页→示例→M012→诊断→授权修复→复验→导出报告可自动化或有脚本/记录 | TODO | `tests/e2e/` 或 `docs/audit/browser-e2e.md` |

## 阶段四：Agent 能力与 Coding 协作

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T301 | P1 | 统一工具注册表与 Schema | 每个工具有名称、用途、输入/输出、超时、错误类型、权限范围和测试 | TODO | 建议 `oracle_guard/agent/tools/` |
| T302 | P1 | 封装只读仓库/变更/需求工具 | `inspect_repository`、`inspect_changes`、`read_requirements` 不修改文件 | TODO | `git_tools.py` 可复用 |
| T303 | P1 | 封装验证准备/校验/预检/验收工具 | `check_manifest`、`run_preflight`、`verify_acceptance` 返回结构化结果和证据路径 | PARTIAL | `guard_tools.py` 已有部分 Core 调用 |
| T304 | P1 | 退化证据与修复反馈工具 | `get_regression_evidence`、`generate_repair_feedback` 输出可复制 Markdown/JSON | PARTIAL | `repair_task.md` 已生成，需统一工具接口 |
| T305 | P1 | Agent 执行事件与时间线 | 计划、工具调用、参数摘要、结果摘要、错误、重试、人工确认均写 `events.jsonl` 并在 UI 展示 | PARTIAL | 现有事件文件需扩展统一事件类型 |
| T306 | P1 | 预算、轮数、超时、终止与恢复 | 超预算保存已完成步骤，可查询/恢复；最大工具调用和运行时间生效 | PARTIAL | `ExecutionBudget` 已定义，执行覆盖不完整 |
| T307 | P2 | 合法功能删除人工确认场景 | 识别需求变更，生成范围调整建议，未确认不把预期删除判成测试退化 | TODO | 需新增设计与离线 fixture |
| T308 | P2 | 通用结构化 JSON 质量门禁 | CI/Hook 可读取退出码和 JSON 报告；不依赖 Codex | TODO | CLI/报告 schema 文档 |

## 阶段五：AI Eval、文档与学习材料

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T401 | P1 | Agent 离线 Eval 场景集 | 覆盖完整输入、缺输入、Lost、异常、预算、人工确认、修复复验等；可重复运行 | TODO | `tests/agent_eval/` 或 `eval/` |
| T402 | P1 | 固定工作流 vs Agent 对照报告 | 指标含完成率、工具选择、成功率、结论一致率、证据定位、异常处理、耗时；不夸大样本量 | TODO | `AI_EVALUATION.md` |
| T403 | P1 | Bad Case 库 | 每个案例含输入、预期、实际、根因、修复、回归结果 | TODO | `docs/agent/BAD_CASES.md` |
| T404 | P1 | `PRODUCT.md` | 背景、依据、用户、场景、定位、MVP、价值和边界 | TODO | 引用公开资料 |
| T405 | P1 | `PRD.md` | 功能架构、流程、输入输出、异常状态、非功能需求、验收标准 | TODO | 与网页实现一致 |
| T406 | P1 | `PRODUCT_DESIGN.md` | 信息架构、页面流程、线框/截图、交互决策 | TODO | 浏览器截图 |
| T407 | P1 | `SOLUTION_COMPARISON.md` | 文本变化、覆盖率、总体检出率、逐项差异的适用范围与局限 | TODO | 引用 S01/ShippingCalc |
| T408 | P1 | `AGENT_DESIGN.md` | 架构、工具、循环、状态、上下文、人工确认、安全、终止条件 | TODO | 与代码一致 |
| T409 | P1 | `ACCEPTANCE_CRITERIA.md` | 功能、交互、核心判定、Agent、安全、部署验收清单 | TODO | 可勾选并附命令 |
| T410 | P1 | `RESUME_EVIDENCE.md` | 能力→行为→产物→代码→测试/实验→面试讲法；区分助手与本人实践 | TODO | 不写虚假业务成果 |
| T411 | P2 | 扩展 `LEARNING.md` | 每个知识点含通俗解释、代码位置、追问和本人练习 | PARTIAL | 已有 M1/M2/Demo 章节 |
| T412 | P2 | `CHANGELOG.md` 与 README 更新 | 明确 v3.3 Core 与 Agent MVP 版本范围、启动命令、测试数字 | PARTIAL | README/START_HERE 已有，需同步 79 项和 self-check 范围 |

## 阶段六：最终验收与交付

| ID | 优先级 | 任务 | 验收标准 | 状态 | 证据/位置 |
|---|---|---|---|---|---|
| T501 | P0 | 全量测试 + Core self-check + 完整性检查 | 三条命令全部通过并记录 | DOING | 当前已通过一次，后续修改后重跑 |
| T502 | P1 | 浏览器 E2E 与关键截图 | 核心路径真实操作，保存截图/日志 | TODO | `docs/audit/` 或 `artifacts/screenshots/` |
| T503 | P1 | 干净环境安装验证 | 新虚拟环境按 README 可安装、启动、跑示例 | TODO | 记录 Python/OS/命令/结果 |
| T504 | P1 | 改进前后评分报告 | 按 100 分 rubric 给证据、剩余任务和发布门槛 | TODO | `QUALITY_REPORT.md` |
| T505 | P1 | 最终验收报告 | 已实现/已验证/待实现/待授权/证据不足/受阻分类清楚 | TODO | `FINAL_ACCEPTANCE_REPORT.md` |
| T506 | P2 | 阶段性 Git 提交 | 每个模块独立提交，不提交 `.env`、`agent_runs/`、`assurance/` | TODO | 本地提交；push 需授权 |

## 待人工确认

- 是否允许 push 到 GitHub、创建 Release 或配置公开部署。
- 是否允许批量调用 DeepSeek 做真实 Agent Eval；当前优先离线回放和已有真实任务证据。
- 是否扩展到任意本地 Git 仓库验收；若扩展，需要明确只读/测试执行风险和依赖安装策略。
- 是否接入 CI 第三方服务；默认仅添加 GitHub Actions 文件，不触发发布。
- 期末考试窗口（2027-01-05 至 01-08）前是否冻结新功能、只保留低强度修复和文档收口。
