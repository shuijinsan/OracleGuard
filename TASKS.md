# OracleGuard 产品化任务台账

更新时间：2026-12-25  
当前分支：`agent-mvp`  
当前基线：全量 **102 项测试通过**；UX 专项完成本机 Edge 真实浏览器 E2E **17/17 通过**；`oracle_guard check` 为 `INTEGRITY OK checked 44`；Core `self-check` 为 `VERIFIED`（冻结 Core 65 项）。

状态约定：`DONE` 有命令/文件/测试证据；`DOING` 正在执行；`PARTIAL` 主路径已完成但仍有明确缺口；`TODO` 已确认待做；`BLOCKED` 依赖授权、密钥、外部环境或用户决策。

## 执行原则

1. 不修改冻结 Core 判定算法、baseline、T0、mutants、expected IDs 和历史实验数据，除非有独立设计记录与回归测试。
2. 助手编码、演示和测试通过不等于用户本人闭卷掌握；学习证据按工作区外学习日志单独记录。
3. 不伪造用户访谈、上线、增长、合同、商业收益、真实模型通过率或 offer 结果。
4. 不接入 Codex；优先稳定 CLI、JSON、CI/Hook 和本地网页。
5. 远程 push、Release、公网部署、批量付费模型调用、删除用户文件必须另行授权。

## 阶段一：审计与质量基线

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T001 | P0 | 代码地图与 Core 机制核对 | DONE | `PROJECT_AUDIT.md` |
| T002 | P0 | 修复前全量测试、完整性、自检基线 | DONE | 初始 78 passed；check 44；self-check 曾 NOT_VERIFIED |
| T003 | P0 | 判定器、执行器、完整性、授权和安全审计 | DONE | `PROJECT_AUDIT.md` |
| T004 | P1 | S01 与 ShippingCalc 数据口径核对 | DONE | 历史归档与本轮复现分开标注 |
| T005 | P0 | 审计报告和任务台账 | DONE | `PROJECT_AUDIT.md`、`TASKS.md` |
| T006 | P0 | self-check Core 范围修复 | DONE | `selfcheck.py`、`test_release_scope.py`、`selfcheck_inputs.json` |

## 阶段二：P0 可靠性、安全与完整闭环

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T101 | P0 | loopback Host 校验；公网 Token | PARTIAL | 本地 Host 校验和测试已完成；Token/公网鉴权未做 |
| T102 | P0 | Markdown/JSON 报告导出 | DONE | `report_service.py`、报告 API、Web 按钮和测试 |
| T103 | P0 | Manifest 静态校验与运行前预检 | DONE | `check-manifest`、`preflight-manifest`、`/api/preflight`、`/api/runtime-preflight` |
| T104 | P1 | 超时、坏结果、坏 XML、基线失败和日志闭环 | PARTIAL | 诊断/修复失败均落盘；任务取消、失败轮重试和中断恢复未完成 |
| T105 | P1 | 修复授权 UI、diff、派生 Manifest 和轮次日志 | PARTIAL | S01 固定候选主路径完整；通用候选文件/影响范围表单未完成 |
| T106 | P1 | 打包与命令入口 | DONE | `pyproject.toml`；现有 venv editable install；`oracleguard`、`oracleguard-agent` 帮助命令通过。全新虚拟环境验证见 T503 |
| T107 | P1 | GitHub Actions CI 配置 | DONE | `.github/workflows/ci.yml`；尚未 push，因此未观察 GitHub 远程运行结果 |

## 阶段三：网页产品体验

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T201 | P1 | 五入口信息架构与业务化首页 | DONE | `dashboard_html.py`：首页/快速体验/质量验收/任务记录/原理与评估，Hash 路由与深链；见 `PRODUCT_DESIGN.md`、`UX_AUDIT.md` |
| T202 | P1 | S01 多轮交互矩阵 | DONE | `matrix_service.py`、Web API/UI、`test_agent_web.py` |
| T203 | P1 | M012 通俗证据卡 | DONE | 业务名称、触发输入、正确/错误行为、影响、建议、来源与折叠技术断言 |
| T204 | P1 | 六层结果详情页 | DONE | 业务结论、核心指标、问题样本、修复方案、专业证据、报告行动；修复后结论与初始退化分层展示 |
| T205 | P1 | 首次体验与统一预检编排 | DONE | 一键执行完整性检查→基线试跑→真实验收；执行期间自动刷新任务列表状态；通用跨仓库浏览与实时 SSE 仍为后续项 |
| T206 | P1 | 响应式与可访问性走查 | DONE | 375/768/1440 截图、键盘 Tab 方向键、ARIA、label、焦点样式、日志复制；见 `docs/agent/UX_E2E_REPORT.md` |
| T207 | P1 | 浏览器 E2E 与截图 | DONE | `e2e/ux_walkthrough.py` + 本机 Edge：完整真实任务 `og_20261225T140546Z` 验收/授权修复/复验，17/17 通过 |
| T208 | P1 | 统一中文术语映射 | DONE | `terminology.py`、`/api/terminology`、`docs/agent/UI_TERMINOLOGY.md`；后端状态码保持兼容 |
| T209 | P2 | Manifest 选择与通用文件向导 | PARTIAL | 已提供 `/api/manifests`、版本化/本地上传配置下拉、JSON 上传校验、手动相对路径和 `/api/repair-candidates` 修复候选选择；跨目录浏览、任意授权仓库切换待后续 |
| T210 | P2 | AI 修复建议与自动补丁 | TODO | 当前修复仅使用人工预置 S01 候选；AI 生成与自动生成来源仅保留术语，接入后再展示 |

## 阶段四：Agent 能力与协作接口

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T301 | P1 | 统一工具注册表与 JSON Schema | TODO | 当前工具能力分散在 `guard_tools.py`、`agent_service.py`、`repair_service.py`、`preflight.py` |
| T302 | P1 | 只读仓库/变更/需求工具封装 | PARTIAL | `git_tools.py` 提供固定只读 Git 上下文；需求读取和统一 schema 未完成 |
| T303 | P1 | 预检/验收结构化工具 | PARTIAL | 完整性、运行预检、verify 和证据读取已可由 CLI/Web/服务调用；统一工具接口未完成 |
| T304 | P1 | 退化证据与修复反馈 | PARTIAL | `repair_task.md`、修复摘要和证据 API 已生成；统一可复制 JSON/Markdown 工具未完成 |
| T305 | P1 | 事件时间线 | PARTIAL | `events.jsonl` 与 Web 最近事件已覆盖核心状态；统一工具调用事件类型未完成 |
| T306 | P1 | 预算、超时、终止与恢复 | PARTIAL | 修复轮预算、verify 超时、模型循环上限和失败诊断“按原配置重试”已有；任务取消、断点恢复和修复轮内一键重试未完成 |
| T307 | P2 | 合法功能删除的需求变更确认 | TODO | 需新增需求变更 fixture 和人工范围确认流程 |
| T308 | P2 | 通用结构化 JSON 质量门禁 | PARTIAL | CLI 退出码、`verify_result.json`、报告 JSON 和 CI 可复用；独立门禁 schema 文档/Hook 未完成 |

## 阶段五：AI Eval、文档与学习材料

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T401 | P1 | Agent 离线 Eval 场景集 | DONE | `eval/agent_eval_cases.json`（E001–E011）+ `tests/test_agent_eval_manifest.py`；当前是追溯/回归清单，不是批量模型 benchmark |
| T402 | P1 | 指标口径与对照报告 | DONE | `AI_EVALUATION.md`；未做批量模型对照，明确禁止夸大样本量 |
| T403 | P1 | Bad Case 库 | DONE | `docs/agent/BAD_CASES.md` |
| T404 | P1 | `PRODUCT.md` | DONE | 产品定位、用户、场景、价值和边界 |
| T405 | P1 | `PRD.md` | DONE | 当前 API、状态机、输入输出、非功能需求和未实现项 |
| T406 | P1 | `PRODUCT_DESIGN.md` | DONE | 当前单页结构、核心/异常流程、目标 IA 和可访问性待办；尚无最终截图 |
| T407 | P1 | `SOLUTION_COMPARISON.md` | DONE | 覆盖率、总分、变异测试、LLM 评审和 Agent 方案对比 |
| T408 | P1 | `AGENT_DESIGN.md` | DONE | 模块、时序、授权、安全、预算和后续统一工具建议 |
| T409 | P1 | `ACCEPTANCE_CRITERIA.md` | DONE | 命令、Web 路径、安全、报告和未满足项 |
| T410 | P1 | `RESUME_EVIDENCE.md` | DONE | 能力→产物→证据→面试讲法，并区分助手编码与本人掌握 |
| T411 | P2 | 学习材料与本人练习 | PARTIAL | 工作区外学习日志持续记录；闭卷实现/无提示回答仍需本人完成 |
| T412 | P2 | CHANGELOG 与 README 同步 | DONE | `CHANGELOG.md`、`README.md`、`README.zh-CN.md` 已同步 100 项测试、预检、报告、矩阵、安装和 RC 边界 |

## 阶段六：最终验收与交付

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| T501 | P0 | 全量测试 + check + self-check | DONE | 2026-12-25：100 项测试退出码 0；`checked 44`；self-check `VERIFIED`，证书 `assurance/final_acceptance_selfcheck_rc/certificate.json` |
| T502 | P1 | 浏览器 E2E 与关键截图 | PARTIAL | HTTP/API 自动化测试已覆盖；本轮未形成真实浏览器截图或 Playwright E2E |
| T503 | P1 | 干净虚拟环境安装验证 | PARTIAL | 已在现有 `.venv` 完成 `pip install -e . --no-deps` 和两个 CLI help；未创建全新 venv 联网安装计时 |
| T504 | P1 | 改进前后评分报告 | DONE | `QUALITY_REPORT.md`：初始 62、P0 后 64、RC 保守自评 83 |
| T505 | P1 | 最终验收报告 | DONE | `FINAL_ACCEPTANCE_REPORT.md` |
| T506 | P2 | 本地 Git 提交 | DONE | 按模块形成本地提交；最终收口提交见 `git log`。未 push，远程操作待授权 |

## 阶段七：正规 Agent 工程升级（2026-12-26 任务书）

| ID | 优先级 | 任务 | 状态 | 证据/位置 |
|---|---|---|---|---|
| A001 | P0 | 能力审计与基线 | DONE | `AGENT_CAPABILITY_AUDIT.md`：30 项能力状态、代码位置、缺口和验收门；105 项测试通过，Core self-check `VERIFIED` |
| A002 | P0 | 目标架构与依赖决策 | DONE | `ARCHITECTURE_DECISIONS.md`：确定性 Core、绞杀者迁移、LangGraph 候选版本、工具层、授权补丁、离线模型优先 |
| A003 | P0 | 统一 Tool Registry 与 Trace 骨架 | DONE | 新增 `agent/tools/`、`agent/tracing/`，包装仓库检查、Manifest 校验、预检、验收、任务状态、矩阵证据和报告工具；Pydantic 参数校验、写工具审批门禁、JSONL trace 与密钥脱敏；新增 10 项测试，全量 115 项通过 |
| A004 | P0 | LangGraph Supervisor 状态图 | DONE | 安装并验证 `langgraph==1.3.6`、`langgraph-checkpoint-sqlite==3.2.0`；新增 `agent/graph/`、`AgentGraphState`、Supervisor 条件路由、审批中断/恢复、预算/证据不足分支、节点 trace、内存与 SQLite checkpoint；新增 7 项测试，全量 122 项通过。Core/修复服务的完整生产节点适配与动态补丁在 A005 继续 |
| A005 | P0 | Repair/Reviewer 与动态补丁 | DONE | 已完成结构化补丁 Schema、Prompt/JSON 解析、目标哈希/路径/语法/危险调用/证据门禁、确定性 Reviewer、图内生成→审查→授权等待，以及授权后到 `apply_authorized_repair`/同范围 Core 复验的桥接；修复轮持久化 `patch_candidate.json`、`patch_review.json`。真实模型链路已跑通：`patches/model_generator.py` + `graph/model_repair.py`，任务 `og_20261226T090103Z` 真实诊断 2 次调用 / 3715 tokens + 真实模型补丁 1 次 / 1628 tokens → 门禁通过 → 授权 → 真实 Core `REPAIR_VERIFIED`；两次模型输出失败（截断、`evidence_refs` 逗号串）作为负向样本保留，门禁未放宽；新增 `tests/test_agent_model_repair.py` 5 项，全量 179 项通过 |
| A006 | P0 | MCP Server 与真实 Client 验证 | DONE | 安装并验证 `mcp==2.4.1`、`pydantic==2.14.4`；新增 `mcp_server/`，通过统一工具层暴露 7 个只读工具、2 个 Resources 和诊断 Prompt，提供 stdio 入口与 Client 配置示例；新增 2 项协议/真实子进程测试，全量 132 项通过、`pip check` 无冲突。未暴露补丁应用或修复执行工具 |
| A007 | P0 | 基础 Agent Eval 与网页轨迹 | PARTIAL | 已新增离线行为评测集、路由/轨迹策略/工具安全指标、`oracleguard-eval` 入口、任务轨迹聚合 API 与专业轨迹面板；新增图任务运行时，将 supervisor/node 事件一次性追加到 `events.jsonl`（已修双写）、span 追加到 `trace.jsonl`，轨迹页读取修复轮 Reviewer 审计；Web 授权修复入口已切换到图运行时并落 SQLite checkpoint；全量 144 项通过，HTTP+真实 Core 端到端 10/10。真实模型 Eval 与浏览器轨迹验收仍待做 |
| A008 | P1 | RAG、长期记忆、SQLite 恢复与异步 Job | PARTIAL | 已完成三片：①修复链任务级 SQLite checkpoint（跨 HTTP 请求 `invoke`/`resume`，硬终态与哈希不一致拒绝）；②单机异步 Job（持久化记录、幂等键、协作取消、失败记录、重启后 `INTERRUPTED`，真实 HTTP+Core 9/9）；③跨任务记忆与检索对照（`agent/knowledge`：三级证据、任务审计 harvest、BM25 与结构化混合检索、`GET /api/knowledge`、离线 none/keyword/hybrid 对照；本数据集 keyword 已饱和，无证据支持向量检索）。④Job 续跑（`JobRunner.resume` + `POST /api/jobs/<id>/resume`，只接受 FAILED/CANCELLED/INTERRUPTED，记录 `resumed_from`/`resume_count`，运行中与已成功任务 409 拒绝；3 项单元测试 + 浏览器续跑切片 10/10 通过）。仍待做：记忆压缩、规模变大后的向量检索对照（当前语料无证据支持） |
| A009 | P1 | FastAPI/SSE、Docker Compose 与完整 Eval 工作台 | PARTIAL | 已用标准库实现 `GET /api/streams/tasks/<id>`（SSE，`since` 断点、终态/超时收尾，4 项测试 + 真实任务 20 事件回放），仪表盘新增“后台任务”页（提交、列表、状态、EventSource 实时事件，浏览器 E2E 7/7、截图 `14-jobs-panel.png`）；评测工作台（`GET /api/eval/cases`、`POST /api/eval/run`、前端“Agent 评测”页，6 项测试 + 真实 Edge E2E 8/8、截图 `15-eval-workbench.png`）；未迁移 FastAPI、未写 Docker/Compose（本机无 Docker，无法验证）、任务详情页仍轮询 |
| A010 | P2 | A2A、Redis/Celery、多模型路由与分布式部署 | DEFERRED | 按 ADR-011 后置：本机无 Docker/Redis，无付费模型 Key，无法产出可复核证据；已记录触发条件与验收方式，不以未验证脚手架充数 |

## 仍需授权或后续决策

- 本人已于 2026-12-26 授权继续远程操作；`agent-mvp` 分支已推送到 GitHub。创建正式 Release、合并 `main` 或公网部署前仍需确认具体版本与影响范围。
- 真实 DeepSeek 或其他模型批量调用、动态补丁和 Agent Eval 已获继续授权；执行前固定样本量、模型/Prompt 版本和成本上限，开发与 CI 默认仍使用离线 fake 模型。
- LangGraph、SQLite checkpoint 与 MCP SDK 已安装并写入 `pyproject.toml`；RAG/向量检索、Redis/Celery、Docker 等重依赖在对应任务实际需要时引入。
- 是否扩展到任意本地 Git 仓库；扩展前需明确测试执行风险、依赖安装策略和隔离方案。
- Playwright 与本机 Edge E2E 已用于现有回归；新增浏览器依赖或跨浏览器 CI 仍需另行确认。
- 期末考试窗口为 2027-01-05 至 01-08；考试前是否冻结新功能、只保留低强度修复和文档演练，由本人最终决定。
