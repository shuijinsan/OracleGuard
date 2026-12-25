# OracleGuard 用户体验审计与整改记录

日期：2026-12-25 · 分支 `agent-mvp` · 方法：代码走查 + 真实 HTTP 接口 + 内部启发式评估（模拟 HR/非技术 PM/技术用户，非真实用户访谈）。

## P0：首次理解与核心流程

| ID | 原始表现 | 用户影响 | 修改位置 | 整改方案 | 验证 |
|---|---|---|---|---|---|
| U01 | 首屏是“确定性变异测试内核+Manifest 术语” | HR/PM 30 秒内无法理解价值 | 新首页 `#view-home` | 业务标题、副标题、三类用户价值、场景、实验成果、流程与文档入口；技术术语收进技术详情 | 浏览器走查（本轮记录） |
| U02 | 哈希/基线/诊断三个按钮并列，用户不知顺序 | 首次操作需读文档 | 快速体验/质量验收页 | 一键体验按 完整性→基线试跑→真实验收 自动编排，分步进度；独立预检收进“高级检查” | 接口顺序调用 + 自动化测试 |
| U03 | 无教学引导，直接进入任务详情 | 不理解 7/11→10/11 为何报警 | 一分钟教学 `#view-quick` | 4 步卡片 + M012 输入/正确/错误行为对照，标注“人为构造错误样本”和归档来源 | 静态数据来自 S01 manifest |
| U04 | T0/T1/KILLED/Lost 等英文直接展示 | 非技术用户读不懂 | `terminology.py` + 前端 `T()` | 默认中文业务词，英文码放技术证据区；`/api/terminology` 单一映射 | `test_terminology_endpoint` |
| U05 | 结果页是指标+矩阵+表单的平铺 | 不知道先看什么 | 六层结果结构 | 业务结论→核心指标→问题样本→修复方案→专业证据→报告行动 | 详情渲染测试保持通过 |
| U06 | 修复表单在证据不足时也可能出现，且无预览顺序 | 授权前看不到改什么 | 修复层 | 先展示对象/来源/文件/diff/范围/复验口径，再出现授权勾选与按钮；标注“人工预置候选” | M2 接口测试 |

## P0：前端交互缺陷

| ID | 问题 | 修复 |
|---|---|---|
| B01 | `selectMatrix()` 用 `innerHTML=renderDetail()` 整体重绘后又 `renderMatrixGrid()`，状态与焦点丢失 | 统一为 `renderDetail()` 全量渲染 + 事件委托；轮次 Tab 只更新矩阵区 |
| B02 | 筛选按钮 active 状态依赖整页重绘，搜索时不同步 | `renderMatrixGrid()` 内统一写 `aria-pressed` 与 active class |
| B03 | 空结果文案写死“11 个样本” | 使用 `m.items.length` 与 expected 总数动态生成 |
| B04 | 切换任务保留旧筛选/搜索/证据面板 | `selectRun()` 重置 `matrixState` 与证据请求令牌 |
| B05 | 连续点样本产生请求竞争，旧响应覆盖新样本 | 每任务/矩阵/样本自增 request token，过期响应丢弃 |
| B06 | 诊断/修复期间按钮可重复点击 | 全局 `busy` 锁与按钮 disabled，结束/异常均释放 |
| B07 | `statusClass()` 混用任务态/决策态/修复态颜色 | 拆为 `taskTone/decisionTone/repairTone` |
| B08 | 已确认 Lost 与 INCONCLUSIVE 同时存在时只显示一个面板 | 红色“已确认退化”与黄色“待补证据”并列 |
| B09 | 证据为空时只显示“无文本” | 结合 T0/T1 状态生成“断言全部通过/证据待补/查看日志”说明 |
| B10 | label 未关联控件、Tab 无 ARIA、日志不能复制 | `for/id`、`role=tablist/tab`、`aria-selected`、复制按钮、键盘原生 button |

## P1：体验增强（本轮落地）

- 五入口轻量路由：产品首页 / 快速体验 / 质量验收 / 任务记录 / 原理与评估。
- 样本卡优先显示通俗名称、业务功能、前后结果、变化类型与“查看详情”。
- 执行时间线由 `events.jsonl` 真实事件驱动，业务步骤与技术码分层。
- 修复后指标对比（分数、Lost、Retained、决策）。
- 报告下载、修复工单复制、按当前配置重新验收、跳转任务记录。
- 375/768/1440 响应式栅格、焦点样式、长日志滚动与复制。

## P2：后续版本（写入 TASKS，不在本轮伪装完成）

- 通用项目/Manifest 文件选择向导与任意仓库配置。
- 任务取消、失败轮重试、断点恢复。
- AI 生成修复建议与自动补丁的真实后端。
- Playwright 跨浏览器截图矩阵与 CI E2E；本轮为本机浏览器/HTTP 级验证与内部走查。
- 实时 SSE 进度（当前为同步请求 + 完成后刷新）。

## 完成验证（2026-12-25 真实执行）

- 新版单页模块：`oracle_guard/agent/dashboard_html.py`；`web.py` 只负责路由与 API，首页仍为 `GET /`。
- 术语单一来源：`oracle_guard/agent/terminology.py` 与 `GET /api/terminology`；映射表见 `docs/agent/UI_TERMINOLOGY.md`。
- 浏览器走查：`e2e/ux_walkthrough.py` 调用本机 Microsoft Edge + Playwright，完整执行“一键完整性检查 → 基线试跑 → 真实验收 → M012 筛选/搜索/证据 → 授权修复 → 同范围复验 → 报告下载”。
- 最新完整浏览器任务：`og_20261225T142554Z`，初始结论 `REGRESSION`、丢失 `M012`；授权修复后状态 `REPAIR_VERIFIED`，第 1 轮丢失集合为空。
- E2E 结果：17/17 项通过，浏览器控制台无业务脚本错误；报告 `docs/agent/UX_E2E_REPORT.md`，结构化结果 `docs/agent/ux_e2e_result.json`，桌面/平板/手机截图位于 `docs/agent/screenshots/`。
- 自动化回归：`pytest -q tests` 共 102 项通过，其中包含术语接口、Manifest 列表接口与既有 Web API 契约测试。
- 增强闭环：新增 `GET /api/manifests` 与验收配置下拉候选；业务结论下展示规则/AI 解释、可能原因、修复步骤和 Token 用量；修复轮对比补充 T0/T1 检出率与 Retained 数量。
- 本轮额外修复：已修复任务的业务结论改为“初始退化已修复并完成同范围复验”，避免继续用初始 Lost 显示红色未处理告警；任务切换使用 `detailToken`，证据请求使用 `evidenceToken`；非活动详情面板重置，避免重复 DOM ID 与隐藏面板截获操作；轮次 Tab 仅重绘当前矩阵区。

## 仍在后续版本（P2）

- 通用项目选择、Manifest 可视化浏览/上传与任意授权仓库配置；当前已支持本仓库版本化 Manifest 下拉候选和手动相对路径。
- 任务取消、失败轮重试、断点恢复与实时 SSE 进度。
- AI 生成修复建议、自动补丁的真实后端；当前只接入人工预置 S01 候选。
- 跨浏览器与 CI 定时 E2E；本轮为 Windows + 本机 Edge 的内部启发式评估和模拟用户任务验证，不代表真实用户访谈或线上使用数据。

## 验证口径

后端 API 字段、状态码、Core 判定与授权逻辑保持不变；`tests/test_agent_web.py` 与全量 pytest 作为接口和判定回归。浏览器交互由 `e2e/ux_walkthrough.py` 与 `docs/agent/UX_E2E_REPORT.md` 记录。
