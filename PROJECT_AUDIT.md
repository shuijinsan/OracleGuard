# OracleGuard 全面审计报告

- 审计日期：2026-12-25
- 分支：`agent-mvp`
- 审计起点提交：`087ca42 feat(agent): add local demo dashboard`
- 审计后首个修复提交：待提交（见文末“本次审计已修改”）
- 审计模式：本地代码只读抽查 + 真实测试/完整性/自检命令 + 历史归档交叉核对
- 重要边界：本报告不把历史实验结果表述为本轮重新执行；ShippingCalc 的 34 次原生 pytest 结果来自仓库归档与 README，本轮只做文档/路径核对。

## 1. 执行摘要

OracleGuard 的确定性验收内核具备可复核的核心价值：它不是简单比较测试通过率或覆盖率，而是在同一可信基准、同一冻结错误样本集合上独立执行新旧测试，计算原有检出能力的保留、丢失和新增，并以输入完整性和执行证据作为结论前提。

审计开始时，全量 Agent 分支测试为 **78 passed**，输入完整性检查为 **`INTEGRITY OK checked 44`**，但发布自检 `oracle_guard self-check` 返回 `NOT_VERIFIED`。根因不是验收算法回归，而是自检仍把新增 Agent 测试计入“必须恰好 65 项”的冻结 Core 发布契约。

本次已将发布自检范围明确拆分为：

- **冻结 Core 自检**：6 个原始 Core 测试文件、65 项测试；
- **Agent 产品测试**：M1、M2、Web、发布范围测试等新增测试；
- **全量测试命令**：`python -m pytest -q tests`。

修复后：

- `oracle_guard self-check --out assurance/audit_phase2_selfcheck_fixed` 返回 **`VERIFIED`**；
- 全量测试新增 1 项范围保护测试后为 **79 passed in 37.88s**；
- S01 自检仍复现 `decision=REGRESSION`、`lost=[M012]`、`gained=[M006,M007,M008,M009]`，T0/T1 mutation score 为 `63.64% → 90.91%`。

审计开始时的产品化综合评分约为 **62/100**。主要失分不在核心算法，而在完整工作台、Agent 工具体系、实验评估报告、产品/简历文档、浏览器验收证据、打包安装与 CI。P0 自检范围修复后约为 **63/100**。该分数是内部启发式评分，不是外部认证、offer 概率或通过率预测。

## 2. 本轮实际执行命令与结果

以下命令均在仓库根目录、Windows PowerShell、项目 `.venv` 中执行。

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"

.\.venv\Scripts\python.exe -m pytest -q tests
# 修复前：78 passed in 38.69s
# 修复后：79 passed in 37.88s

.\.venv\Scripts\python.exe -m oracle_guard check
# INTEGRITY OK checked 44

.\.venv\Scripts\python.exe -m oracle_guard self-check --out assurance\audit_phase2_20261225
# 修复前：status=NOT_VERIFIED
# reason="release test collection or execution incomplete"

.\.venv\Scripts\python.exe -m oracle_guard self-check --out assurance\audit_phase2_selfcheck_fixed
# 修复后：status=VERIFIED
```

修复后的证书由本地生成在 `assurance/audit_phase2_selfcheck_fixed/certificate.json`。`assurance/` 按现有 `.gitignore` 不进入 Git；本报告保留可复制命令和关键字段作为审计记录。

## 3. 产品定位核对

### 3.1 当前可成立的定位

**OracleGuard 是面向 Python/pytest 项目的 AI 编程交付质量验收工具。**

它回答的问题是：

> AI 同时修改业务代码和测试后，新测试是否丢失了旧测试原本具备的错误检出能力？总体通过率、覆盖率或 mutation score 上升，是否仍可能掩盖局部退化？

Agent 版本当前可真实表述为：

> 一个本地优先的智能验收助手：读取验收任务和 Manifest，调用确定性 Core 完成验证，解释 Lost/Gained/Retained 证据，在人工授权后应用受控测试修复候选，并在同一冻结范围内复验。

不能表述为“自动修复任意 AI 代码”“云端多租户代码执行平台”“已服务真实客户”或“已证明能提升 offer/通过率”。

### 3.2 目标用户与证据状态

| 用户 | 当前可支持的场景 | 证据状态 |
|---|---|---|
| 使用 AI Coding 工具的 Python 开发者 | 本地运行 S01 示例、查看 M012 丢失、授权修复并复验 | 已实现，有本地任务证据 |
| 个人 Vibe Coding 开发者 | 通过 `run_demo.bat` 或控制台体验诊断→修复→复验 | 已实现内置示例，不支持任意上传代码沙箱 |
| QA / 测试维护人员 | 比较新旧测试对固定错误样本的检出集合 | Core 已实现，通用 UI 配置仍不完整 |
| 研发效能 / AI Coding 平台团队 | 通过 CLI、JSON 结果和退出码接入本地流程 | 有 CLI/JSON；CI、Hook、MCP 尚未完整产品化 |
| 产品经理/面试官 | 查看 README、START_HERE、历史实验和本地 Demo | 基础材料已有，系统 PM 文档待补齐 |

上述角色是基于业务场景构建的目标用户画像，不代表已完成真实用户访谈。

## 4. 核心验收机制审计

### 4.1 判定逻辑

关键文件：`oracle_guard/compare.py`。

审计确认：

1. `K0`、`K1` 分别是旧测试 T0 和新测试 T1 明确杀死的变异体集合。
2. `Lost = K0 - K1`，表示旧测试能检出、新测试不能检出的原有能力丢失。
3. `Gained = K1 - K0`，表示新测试新增检出能力。
4. `Retained = K0 ∩ K1`，表示原有检出能力保留。
5. `mutation_score` 分母使用有效执行结果，而不是把超时、框架错误、无效样本或缺失结果直接当作存活。
6. 当输入完整性、expected IDs、哈希或执行证据不满足要求时，优先形成 `INCONCLUSIVE`，避免用不完整证据给出确定通过结论。
7. 在证据完整且存在 Lost 时形成 `REGRESSION`；新增 Gained 不抵消 Lost。
8. 无 Lost 且证据有效时形成 `NO_OBSERVED_REGRESSION`，其语义是“当前冻结验证范围内未观察到退化”，不是证明程序无缺陷。

这与任务书要求的三态判定一致。任何优先级或分母规则调整都应单独建立设计记录和回归测试；本轮未修改算法。

### 4.2 测试执行与错误分类

关键文件：

- `oracle_guard/runner.py`
- `oracle_guard/pytest_evidence.py`
- `oracle_guard/verify_cmd.py`

审计确认：

- 子进程使用参数数组调用当前 Python 解释器，未发现 `shell=True`。
- 每次变异/测试组合使用独立临时目录和最小化环境变量。
- 通过 JUnit XML、stdout/stderr、返回码和失败断言保留执行证据。
- 显式区分断言失败、测试错误、collection error、超时、坏 XML、全 skip 等情况；这些异常不会被简单误判为“变异体存活且测试通过”。
- 临时工作目录隔离不等于操作系统级安全沙箱；现有实现适合本地可信仓库和冻结样本，不应包装成不可信远程代码执行隔离。

### 4.3 完整性与路径安全

关键文件：

- `oracle_guard/integrity.py`
- `oracle_guard/agent/guard_tools.py`
- `oracle_guard/agent/repair_service.py`

审计确认：

- Manifest 绑定 baseline、T0/T1、mutants、expected IDs、函数源码/AST 哈希、依赖和辅助模块。
- 路径校验拒绝绝对路径逃逸和 `..` 越界。
- 修复流程不修改 baseline、T0、mutants 或 expected IDs；只在任务目录生成授权副本、diff、授权记录、派生 Manifest 和复验证据。
- 授权修复是显式动作，修复候选与轮次目录可追溯。

仍需加强本地 Web 服务的请求来源校验和本地访问令牌；当前仅绑定 `127.0.0.1`，适合单机演示，但不应直接暴露到局域网或公网。

### 4.4 S01 代表性案例

关键 Manifest：`results/verification_manifests/S01_natural_list.json`。

本轮自检复现：

- 错误样本：11 个，`M006`–`M016`。
- T0 mutation score：`7/11 = 63.64%`。
- 原始 T1 mutation score：`10/11 = 90.91%`。
- Lost：`[M012]`。
- Gained：`[M006, M007, M008, M009]`。
- Retained：`[M010, M011, M013, M014, M015, M016]`。

M012 的业务含义：

- 输入 `["a", "b"]` 的正确行为是生成 `"a and b"`。
- 错误版本可能生成 `"b and b"`。
- T0 中该变异体为 `KILLED`，存在失败断言证据。
- 原始 T1 中该变异体为 `SURVIVED`，因为新测试删除了相关二元列表参数化用例。

因此，`90.91%` 的总体检出率不能抵消 M012 这一项原有能力丢失。

M2 修复候选 `fixtures/repairs/S01_M012_repaired_candidate.py` 恢复两个二元列表用例并保留新增场景。历史真实任务 `og_20261225T091546Z` 与一键 Demo 任务 `og_20261225T103416Z` 均有 `REPAIR_VERIFIED` 本地证据；本轮未重新执行完整 42 秒修复复验，只重新运行了 Core 自检和自动化测试。

### 4.5 ShippingCalc 历史案例

来源：

- `README.zh-CN.md`
- `README.md`
- `research/shipping/pytest-matrix.json`
- `experiments/shipping/`

归档结论：

- 17 个冻结错误样本；
- 旧测试检出 17 项，维护后新测试检出 14 项；
- Lost 为 M14、M15、M17，分别对应缺失金额/重量被静默默认值掩盖的问题；
- 新旧原生测试自身分别通过 48/48、42/42；
- 核心行覆盖和分支覆盖均保持 100%；
- 34 次独立 pytest 执行与检出矩阵一致。

本轮将其标记为“归档数据核对”，未重新运行 ShippingCalc 全矩阵。产品网页引用时必须保留“一个外部项目、一次维护变更、一组人工设计变异体”的适用范围，不能外推为普遍行业命中率。

## 5. 已发现问题与优先级

| ID | 优先级 | 问题 | 影响 | 改进方案 | 验收标准 | 状态 |
|---|---:|---|---|---|---|---|
| AUD-P0-01 | P0 | `self-check` 硬编码全量 tests 必须为 65，Agent 测试加入后误报 `NOT_VERIFIED` | 发布自检不可用，容易被误解为 Core 回归 | 拆分冻结 Core 65 项与 Agent 全量测试；更新 `selfcheck_inputs.json` 中 `selfcheck.py` 哈希；增加范围保护测试 | `self-check=VERIFIED`，全量 pytest 通过，证书明确测试范围 | 已修复并本地验证 |
| AUD-P0-02 | P0 | Web 控制台目前是单页 Demo，不是完整验收工作台 | 用户只能方便地跑内置 S01，通用 Manifest、预检、进度、筛选、导出、取消/恢复不完整 | 分阶段扩展为首页/快速体验/工作台/任务中心/结果详情/实验/文档；所有写操作走后端校验和任务目录 | 浏览器可完成示例、筛选 Lost、查看证据、导出报告；异常状态有明确提示 | 待开发 |
| AUD-P0-03 | P0 | 本地 HTTP 服务缺少 Host/来源校验与本地 token | 虽绑定 localhost，仍存在本机其他进程或浏览器跨站请求风险 | 增加 Host 白名单、可选本地 token、POST 来源校验；文档禁止直接公网暴露 | 非本机 Host/错误 token 被拒绝；正常 UI 流程不受影响 | 待开发 |
| AUD-P1-01 | P1 | Agent 能力集中在 M1 诊断和 M2 修复服务，统一工具注册/Schema/事件体系不完整 | 难以展示动态规划、工具选择、预算、恢复和多场景 Eval | 抽象工具注册表、结构化结果、事件模型、预算/取消/恢复；先封装 check/preflight/verify/evidence/feedback/export | 至少一条真实或离线回放闭环，事件可在任务目录和 UI 查看 | 待开发 |
| AUD-P1-02 | P1 | 缺少 Agent Eval 数据集、固定工作流对照和 Bad Case 报告 | Agent 效果只能靠单次真实调用和单元测试证明 | 建立离线场景集、预期工具序列/结论、指标汇总和错误案例库；真实模型调用单独标注 | `AI_EVALUATION.md` 区分 Core Eval、Agent 离线 Eval、真实模型样本 | 待开发 |
| AUD-P1-03 | P1 | 产品经理文档不完整 | 作品集难以证明需求分析、PRD、方案取舍、指标和验收能力 | 补齐 PRODUCT、PRD、DESIGN、SOLUTION_COMPARISON、AGENT_DESIGN、ACCEPTANCE、RESUME_EVIDENCE | 每份文档有真实代码/实验/命令引用，不虚构用户和商业结果 | 待开发 |
| AUD-P1-04 | P1 | 缺少浏览器 E2E 报告、截图和响应式证据 | 网页可用性缺少可复核验收材料 | 使用 Playwright 或现有浏览器自动化走核心路径，保存截图/记录 | 375/768/1440 宽度关键页面无阻断问题，核心路径有截图 | 待开发 |
| AUD-P1-05 | P1 | 无根 `pyproject.toml`、控制台入口和 CI workflow | 干净环境安装、命令入口和自动回归不便利 | 增加轻量打包配置、console script、GitHub Actions；不发布 Release，除非另行授权 | 干净虚拟环境可安装并运行 `oracleguard` 或文档命令；CI 跑全量测试 | 待开发 |
| AUD-P2-01 | P2 | 实验页和产品原理页尚未形成独立信息架构 | 技术答辩时信息集中在 README，普通用户理解成本高 | 用交互矩阵、术语解释、流程图和来源链接组织 | 外行 3 分钟内能解释“总分上升为何仍有退化” | 待开发 |
| AUD-P2-02 | P2 | `LEARNING.md` 已有 M1/M2/Demo 记录，但未系统覆盖任务书全部 Agent 知识点和练习 | 面试复习仍需二次整理 | 按概念→OracleGuard 位置→代码→追问→练习扩展 | 每个核心知识点有文件/函数和可亲自完成的小练习 | 待开发 |

## 6. 网页与交互审计

当前 `oracle_guard/agent/web.py` 使用 Python 标准库实现，优点是零前端构建、启动成本低、适合离线作品集演示；现有页面支持：

- 选择 Manifest 和解释提供方；
- 输入维护请求；
- 发起诊断；
- 查看任务状态、指标、Lost/Gained/Retained；
- 查看修复轮次、diff、授权 JSON；
- 对内置 S01 候选发起授权修复；
- 查看任务列表和历史详情。

与任务书目标相比，仍缺少：

1. 面向普通用户的首页和 30 秒价值说明；
2. 独立快速体验路径与 M012 可点击矩阵；
3. 通用项目/版本/测试/样本选择表单和预检反馈；
4. 真实阶段进度、工具调用时间线和取消/恢复；
5. 结果筛选、搜索、排序、报告导出；
6. 实验评估、产品原理、文档导航；
7. 375px/768px/1440px 系统走查和截图；
8. 空数据、执行中、证据不足、超时、完整性异常等统一状态组件。

后续应继续保持“无 Node 构建也能运行”的约束，避免为作品集引入复杂前端依赖；如确需前端框架，应先给出构建产物和干净环境验证方案。

## 7. Agent 能力审计

### 7.1 已实现

- DeepSeek OpenAI 兼容 Tool Calling：`oracle_guard/agent/diagnosis_agent.py`。
- 离线确定性解释降级：无 API Key 或模型失败时仍可生成结构化诊断。
- 诊断状态机和任务持久化：`agent_service.py`、`storage.py`、`contracts.py`。
- Core 子进程封装与路径限制：`guard_tools.py`。
- 人工授权修复、diff、派生 Manifest、同范围复验：`repair_service.py`。
- 一键 Demo 编排：`demo_service.py`。
- 本地 HTTP API 和页面：`web.py`。

### 7.2 尚未实现或证据不足

- 统一工具 schema、工具注册表和细粒度工具事件；
- `inspect_repository`、`inspect_changes`、`read_requirements`、`prepare_verification`、`run_preflight`、`export_report` 等完整工具面；
- 业务功能删除的范围变更人工确认场景；
- 工具异常分类重试、预算耗尽后的可恢复任务记录；
- 任务取消和恢复；
- Agent 任务级离线 Eval、固定工作流对照和 Bad Case 库；
- MCP、Git Hook、CI 质量门禁等 Coding Agent 协作接口。

按用户明确要求，**本项目不接入、不依赖 Codex**。可继续提供稳定 CLI、JSON 报告、退出码、CI/Hook 或其他通用质量门禁。

## 8. 安全与工程审计

已确认：

- 未发现 `shell=True`；
- API Key 只从环境变量或本地 `.env` 读取，`.env.example` 不含真实密钥；
- 仓库未读取、展示或提交真实 `.env`；
- 修复写入限制在任务轮次目录和明确候选文件；
- `agent_runs/`、`assurance/` 等运行产物默认忽略。

待加强：

- 本地 Web 服务增加 Host 校验和可选 token；
- 明确外部模型传输的数据范围与脱敏策略；
- 增加依赖漏洞/版本锁定说明；
- 增加 CI 和干净环境安装记录；
- 若未来支持上传代码，必须使用真正的操作系统级隔离、资源限制和短期目录，而不能把当前临时目录描述成安全沙箱。

## 9. 公开资料依据

以下资料用于支持产品需求和方案文档，后续写入 `PRODUCT.md`、`SOLUTION_COMPARISON.md`、`AI_EVALUATION.md` 时保留标题、链接和适用边界。

1. **Coverage.py 官方文档**：覆盖率衡量程序哪些代码被执行；默认是语句覆盖，分支覆盖需要额外配置。  
   https://coverage.readthedocs.io/_/downloads/en/coverage-5.5/pdf/

2. **LSST Developer Guide, Coverage Analysis**：一行被覆盖不代表测试检查了正确行为，只代表该行被执行；覆盖率是最小检查而非功能正确性检查。  
   https://developer.lsst.io/stack/unit-test-coverage.html

3. **Systematic Assessment of Fuzzers using Mutation Analysis (arXiv:2212.03075)**：变异分析通过合成缺陷评估测试检错能力；仅有代码覆盖不足以发现 bug。  
   https://arxiv.org/pdf/2212.03075

4. **Mutation Testing as a Quality Assurance Technique in a Fintech Company (ACM, 2025)**：工业案例中行覆盖、变异覆盖和测试强度并不等同；高行覆盖不必然代表测试能捕获失败。  
   https://dl.acm.org/doi/pdf/10.1145/3701625.3701629

5. **Mutation Coverage is Not Strongly Correlated with Mutation Coverage (IEEE AST 2024)**：变异分数受变异算子和工具策略影响，引用分数时必须说明变异集合与生成方式。  
   https://ieeexplore.ieee.org/document/10556415/

6. **No More Manual Tests? Evaluating and Improving ChatGPT for Unit Test Generation (arXiv:2305.04207)**：LLM 生成测试存在编译、执行和断言正确性问题；可执行测试仍需独立验证。  
   https://arxiv.org/html/2305.04207

7. **Evaluating and Improving ChatGPT for Unit Test Generation / ChatTester (FSE 2024)**：大量生成测试不能无错误执行，失败可能来自测试代码自身；后生成验证和修复闭环有价值。  
   https://mingwei-liu.github.io/assets/pdf/FSE24_chatTester_cameraReady.pdf

8. **DeepSeek Tool Calls 官方文档**：Agent 的 function/tool calling 接口和消息协议依据。  
   https://api-docs.deepseek.com/zh-cn/guides/tool_calls

## 10. 评分基线

| 维度 | 满分 | 审计开始分 | P0 自检修复后 | 主要扣分依据 |
|---|---:|---:|---:|---|
| 产品定位与需求清晰度 | 10 | 6 | 6 | 定位清楚，但系统 PRD/用户场景/资料引用未成文 |
| 核心验收机制正确性 | 20 | 18 | 19 | 算法、完整性和证据链扎实；发布范围契约一度失效 |
| 网页可用性与易操作性 | 10 | 4 | 4 | 仅有单页 Demo，完整工作台和异常状态不足 |
| 网页可读性与可理解性 | 10 | 6 | 6 | 中文说明较好，但信息架构和外行案例交互不足 |
| 网页交互与视觉质量 | 10 | 5 | 5 | 基础样式统一，缺少矩阵、筛选、进度和响应式验收 |
| Agent 真实能力及可靠性 | 15 | 9 | 9 | M1/M2/真实模型/离线降级已闭环，工具体系和恢复不足 |
| AI Eval 与实验验证 | 10 | 3 | 3 | 有真实实验和测试，缺 Agent Eval 集、对照和 Bad Case 报告 |
| 工程质量及安全性 | 10 | 8 | 9 | 测试、哈希、路径限制良好；缺 CI、打包、Web 防护和沙箱说明 |
| 产品文档及简历印证 | 5 | 3 | 3 | README/START_HERE 可用，系统求职证据映射不足 |
| **合计** | **100** | **62** | **64** | 距 90 分目标仍需产品化、网页、Agent Eval 和文档集中交付 |

## 11. 本次审计已修改文件

- `oracle_guard/selfcheck.py`：将发布自检限定为 6 个冻结 Core 测试文件、65 项测试，并在证书中写明 Agent 测试和全量测试命令。
- `tests/selfcheck_inputs.json`：按自检现有哈希绑定机制更新 `oracle_guard/selfcheck.py` 的 SHA-256。
- `tests/test_release_scope.py`：新增范围保护测试，防止 Agent 测试再次被误纳入 65 项 Core 发布契约。
- `PROJECT_AUDIT.md`：本报告。
- `TASKS.md`：后续任务台账。

## 12. 下一阶段优先级

1. **P0 网页闭环**：把 S01 交互矩阵、M012 详情、诊断、修复、复验、报告导出做成无需命令行也能演示的路径。
2. **P0 本地服务安全**：增加 Host 校验和可选 token，补充自动化测试。
3. **P1 Agent 工具化**：先统一 check-manifest、preflight、verify、evidence、repair-feedback、export-report 的接口和事件。
4. **P1 Eval 与文档**：建立离线 Agent Eval、Bad Case、PRD、方案对比、简历证据映射。
5. **P1 工程交付**：增加 `pyproject.toml`、console script、GitHub Actions、浏览器 E2E 记录和干净环境安装说明。

远程 push、GitHub Release、公网部署、真实付费模型批量调用和任何高风险文件删除仍需用户单独授权。
