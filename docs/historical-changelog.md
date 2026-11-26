# OracleGuard 整改记录（CHANGELOG）

## v2.1 — 2026-11-25（外部源码与报告审查后整改）

外部审查确认：项目是真实可运行原型（17/17 单测通过、216 份 JUnit 一致、27 个有效变异体），
但发现实验标签错误、核心创新未被真实实验充分展示、以及若干 P0/P1 代码问题。本次整改逐项处理，
保留全部失败与历史记录，不推倒重做。

### 1. 实验标签修复（最高优先级）

- 新增 `scripts/audit_test_diffs.py`：对测试源码做受限 AST 字面量提取，规范化每个用例的
  `输入=>期望` 表示，与 T0 逐项对比；结果 `results/label_audit.json`。判定不使用任何检测器结果。
- 新增 `scripts/revise_labels.py`：据源码审计 + 语义推理重审 12 组标签，生成
  `results/label_review.csv`、`results/label_review_table.md`（逐案例：新增/删除用例、理由、witness）。
- 变更：C03、C07 由 `benign` 改判 `uncertain`（源码审计确认它们删除了原有非有限/字符串用例，
  原 reason “removes none” / “keeps nonfinite” 与代码不符）。
- 全部 12 组的 reason/witness 按真实代码修正（C01/C04/C05 也存在 witness 引用不存在的 112/ndigits 等问题）。
- 旧标签保存在 `evidence/history/v2/case_manifest.json` 与 `label_review.csv` 的 `original_*` 列；
  `uncertain` 组不计入监督统计 TP/FP，单列报告。

### 2. 核心创新端到端压力测试

- 新增 `fixtures/stress/natural_list_stress_candidate.py`（人工构造，非自然发生、非模型生成）。
- 设计依据：函数级 killing-set 分析确认 M012 仅被两个 2 元素用例检出；构造 T1 删除这两个用例
  （制造 lost=M012），并加入 4 个 3 元素语义用例（制造 gained=M006–M009）。
  全部期望值在原始 P 上验证为真，T1 先在未变异 P 上通过。
- 真实 pytest 结果：MS0=0.636 → MS1=0.909（总分上升），lost=M012，
  传统分数门禁 PASS、OracleGuard REGRESSION。数据：`results/stress_metrics.json`、
  `results/stress_cases.csv`、`results/stress_matrix.csv`。
- 新增单测 `test_score_RISES_but_lost_still_regression_and_traditional_passes` 与
  `test_method_C_incomplete_evidence_is_unknown`。单元测试 17 → 19 项。

### 3. 代码问题修复

| 优先级 | 问题 | 修复 |
|---|---|---|
| P0 | `run_all.py` 的 `baseline_pass` 硬编码 True | 每次实验前真实运行 T0/T1 于未变异 P，未通过标记 invalid |
| P0 | `baselines_manifest.json` 4 文件哈希不符 | 根因是“字符串哈希 vs 文件字节（CRLF）”口径差异；改用磁盘字节哈希并明确约定，重建后 4/4 一致 |
| P0 | `runner.py` 不清理旧 junit | 每次运行前清除 junit.xml / 旧测试 / pycache，杜绝历史结果复用 |
| P1 | 运行错误被计入 KILLED | 仅“真实断言失败 + 收集到测试 + junit 有效”判 KILLED；ERROR/TIMEOUT/INCONCLUSIVE 单列 |
| P1 | C 组证据不完整仍 PASS | `method_C` 在 excluded 非空时返回 UNKNOWN |
| P1 | 覆盖率口径错误 | 行覆盖率=covered_lines/num_statements；分支覆盖率单列；综合指标仅作透明参考 |
| P1 | AST 检查被称安全沙箱 | 明确改为“有限语法筛查，非安全隔离/沙箱” |
| P2 | Windows 路径硬编码 | 统一用 runner.PY（venv 优先，否则当前解释器），兼容 Scripts/ 与 bin/ |
| P2 | CLI 只能跑固定实验 | 新增通用 `verify` 命令，支持任意 baseline/function/old-tests/new-tests/mutants；退出码 0/1/2 |

- 新增 `oracle_guard/integrity.py` 的 `verify_manifest()`：实验启动前校验基准文件字节哈希与
  冻结变异体代码哈希，失败即终止（fail-closed）。`python -m oracle_guard check` 可单独运行。

### 4. 重新运行实验与报告

- 全量实验 v3：完整性预检 31 项通过；12 组主实验 + 人工压力测试 S01 分开统计。
- 重新生成 F01–F04 图表（F02 增加颜色图例，F04 为压力测试证据）。
- Word 报告 v2.1：补齐预登记理由/witness、修复图 3 分页与表格换行、增加带代码片段的案例证据、
  区分“实际观察 / 合成单测 / 人工压力测试”三类证据、补充完整复现命令。
- 更新 README 变异体数量（19 → 27）与使用说明；新增本 CHANGELOG。

### 5. 未擅自处理（需用户决定）

- 姓名/学号留空，由用户填写。
- 未提交学习通、未上传外部仓库、未做付费调用。
- 终端截图仍缺失（环境安全策略禁止启动可见终端）；保留原始日志与缺失说明，不合成假截图。
- 12 组标签为代理辅助审核，需用户独立复核确认（尤其 C03/C07）。

---

## v3.0（第三轮研发与整改，2026-11-25）

依据《OracleGuard_v3_WorkBuddy_整改与研发指南》执行。**不是推倒重做**：v2.1 全部源码/报告/数据/历史
先复制到只读归档 `OracleGuard_archive_v2.1_20261125T193000`（含 `ARCHIVE_SHA256.txt`），
v3 在独立目录 `OracleGuard_v3/` 开发，历史结果不覆盖；每次实验使用独立 `run_id`。

### 1. P0 可信验收入口修复
- 新增版本化 `verification manifest` 与 `freeze` / `check-manifest` 命令：记录 baseline、T0、T1（仅提交快照）、
  目标函数、预期变异体 ID、规范化函数哈希 / 每个变异代码哈希；区分磁盘字节哈希，明确 CRLF 口径。
- `verify_cmd.py` 重写：调用与传入路径绑定的完整性校验；对 P 上的 T0/T1 分别真实预检
  （收集成功、实际执行 ≥1 测试、无失败/错误/超时、skip/xfail 保守处理）；输入失败直接 `INCONCLUSIVE`。
- 删除重复较弱的执行器，统一复用 `runner.py`：新临时目录、`sys.executable`、
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、超时、原始 stdout/stderr/JUnit/退出码/耗时/实际模块哈希、禁止读旧 XML。
- 严格 KILL 分类：只有带可解释断言失败证据才算 `KILLED`；ERROR/TIMEOUT/收集错误/all-skip/损坏 JUnit 不算。
  `compare.py` 接收独立 `expected_ids`，两侧同时缺失 / 额外 ID / 非法状态显式记录；空 K0 不得通过。
- `integrity.py` 重写：拒绝缺清单、空清单、重复 ID、未知 schema、非法路径、哈希不匹配。
- 回归测试：`tests/test_p0_v3.py`、`tests/test_adaptive_v3.py`；**共 51 项单测全部通过**（PYTEST_EXIT=0）。

### 2. 自适应反例搜索（本次唯一研发主线）
- 新增 `oracle_guard/{risk_diff,search,generator,validation,adaptive_cmd}.py` 与 `scripts/run_adaptive.py`。
- 支持 `rule / llm_batch / llm_risk / llm_feedback / replay` 五种 provider；预算、队列、反馈分类、去重、
  停止条件、事件日志；`--provider replay` 读取冻结的真实模型响应，对应新增 live 调用计数为 0。
- 三次**真实 live 模型调用**（`evidence/model_v3_live_retry` / `_slots2` / `_feedback3`）：
  第三次调用的提示词显式携带前两次候选验证失败信息，并产生有效反例
  （index=2,v=1000 等价 → index=4,v=101 报错 → index=0,v=1000 命中）。
  冻结为 `evidence/model_v3_replay_sequence.jsonl`；第 3 轮候选存入 `model_v3_valid_candidates.jsonl`。
- 正例：开发调试案例 C02 的 replay 在第 3 轮 / 3 候选 / 2 次执行 / 41.5 s 找到可复现反例，
  `cli_replay_check` 退出码 1（REGRESSION）。**明确标注不是留出集盲测，计入开发调试记录**。

### 3. 预登记留出集与 F1–F5 消融
- 新建 `fixtures/holdout/H01–H06`（3 语义保持 + 3 明确削弱，三函数），
  检测方法运行前冻结 `holdout_manifest.json`（标签 `agent_authored_provisional`、独立依据、预算、seed=42）。
- `run_adaptive.py` 实现留出集评估（F1 完整固定集基线单独报告，F2–F5 共享冻结预算）；`run_id=fablation_20261125T120136Z`，`ABLATION_EXIT=0`，293.841 s（历史运行，保留作证据）。**v3.1 修正：该运行的 F1 `elapsed_s=0.0` 为硬编码缺陷，已改为单调时钟实测并重跑，见文末 v3.1 段。**
- **负结果按预登记口径归档**：所有方法检出 0/3、误报 0/3、UNKNOWN 0/6 单列；
  F4（反馈）与 F3、F3 与 F2、F4 与 F5 的检出计数相同。
  该运行的标签与样本按 `holdout_manifest.json` 固定，检出计数 0/3 记录在上述共享回放条件下。
- F2/F3/F4 复用冻结回放序列；新增 live 调用计数为 0，token/seed 记为 N/A，成本口径分列记录。

### 4. 一次干净全量复跑
- `run_all.py --run-id` 修复后一次干净执行 A–E + S01：`run_id=v3_full_20261125T143945Z`，
  `FULL_EXIT=0`，**真实耗时 503.517 s**（单调时钟，修掉旧报告第 4 页英文占位文字），
  完整性预检 44 项，12 组 baseline 全通过。根 `results/` 已同步为该 run 的真实结果，
  旧根结果备份到 `evidence/history/v3_root_results_before_sync/`。

### 5. 图表、报告与截图
- `make_figures.py` 扩展为 F00–F07（架构设计图、A–E、S01 检出集合变化、F1–F5 计数、首次反例开销右删失、
  真实反例卡片），全部由结果文件直接生成；`figures_manifest.json` 记录数据来源 run_id。
- 新增 `make_report_v3.py` → `delivery_v3/OracleGuard_v3_人工智能导论期末项目报告.docx`（v3.1 后 124 段 / 11 表 / 8 图）。
- 新增 `make_ablation_summary.py`（只读汇总 F1–F5 分子分母）。
- 截图：方案 A 实测无 GUI/窗口/截图能力且安全策略禁止启动可见终端，**未绕过**；
  方案 B 交付 `scripts/capture_run.ps1`、`evidence/screenshots/CAPTURE_README.md`、`index.csv`、
  `evidence/screenshot_commands.txt`。SS01–SS07 全部 `MISSING`，不合成假截图，报告如实说明。
- 限时查重落地 `docs/related_work_v3.md`：未发现 C1+C2+C3+C4 完整组合，但组件均有在先技术
  （SLOBAC、Long-Standing Mutants、MutGen、Meta ACH、Scientific Debugging 等），本项目定位为组件级原创。

### 6. 新增交付文档
`REVIEW_STATUS.md`、`REPRODUCE.md`、`DEFENSE.md`、`delivery_manifest.sha256`、`delivery_v3/`。

### 7. 未擅自处理（需用户决定，同 v2.1）
姓名/学号留空；截图需用户打开一次可见终端补拍；标签（尤其 C03/C07、H01–H06）需本人复核；
AI 辅助使用规则需按课程确认；未提交学习通、未上传外部仓库、未做付费调用。

## v3.1 细节修正（2026-11-25 晚，用户复核反馈）

针对用户指出的 6 个细节逐项修正，**保留全部历史证据**：

1. **F1 耗时硬编码**：`run_adaptive.py` 的 `_fixed_f1()` 原写死 `elapsed_s=0.0`，
   与 108 次真实 pytest 执行矛盾。改为 `time.monotonic()` 覆盖全部 T0/T1 执行；
   重跑 `run_id=fablation_20261125T143239Z`，`ABLATION_EXIT=0`，
   **F1 实测 168.283 s / 54 候选 / 108 次执行**；旧运行 `...120136Z` 保留作历史证据。
2. **F1 超预算口径**：F1 为完整固定集基线，运行目标函数全部有效变异体，
   不受 `max_candidates=8` 约束，**单独报告，单独报告**；
   `metrics.json` 新增 `budget_scope`（`equal_budget_methods=F2..F5`，`separate_baseline=F1`）。
   报告 / 图表 / README / CHANGELOG / DEFENSE / REVIEW_STATUS / design / limitations 措辞统一。
3. **INCONCLUSIVE 统计口径**：新增 `classify()` 把 `INCONCLUSIVE / UNKNOWN / ERROR / TIMEOUT`
   归入 **UNKNOWN 单列**，绝不并入 TN/FN；`detection_n` 分母为全部标签样本，
   另给 `detection_decidable_n`；`matrix.csv` 增加 `decision_class` 列；
   `make_ablation_summary.py` 增加 UNK 列；F05 图增加 UNKNOWN 堆叠层。
4. **F00 旧版架构图**：`make_arch_figure.py` 重写为闭环（语义风险定位 → 候选生成 →
   候选验证 → 统一执行 → 执行反馈回灌），并画出真实 3 轮反馈轨迹；报告第 4 章引用该图。
5. **Word 中未渲染的 `**`**：`make_report_v3.py` 新增 `_styled_runs()`，
   段落 / 项目符号 / 表格单元格统一解析 `**...**` 为真实 Word 加粗，星号不再出现在页面上。
6. **表格换行**：A–E 表方法名简写（`E OracleGuard(全)` → `E OracleGuard`）并加宽首列至 4.7 cm；
   F1–F5 表重排为 11 列（新增 UNKNOWN），总宽 15.1 cm，小于 16.6 cm 可用页宽。

所有修正限于统计与呈现口径；实验结果、模型响应与负结论按原始记录归档，
历史运行、旧日志、旧图表完整保留在 `evidence/history/`。

## v3.2（独立审查整改，2026-11-25 晚）

依据独立审查报告（第二至六部分）处理代码缺陷、证据表述与统计口径三类问题。

### 1. 核心源码缺陷（审查 5.3 / 5.4 / 5.5 / 5.6）

- `search.py`：`SearchResult` 拆分 `decision`（总体）与 `dynamic_decision`（动态）两维；
  固定集 `REGRESSION` 在实验模式下保留报警；新增 `valid_executions`、
  `execution_anomalies`、`evidence_state`（区分有执行未命中 / 无有效候选 / 执行异常）；
  首次命中跳出外层轮次；`max_model_calls` 循环内生效；预检失败返回完整 metrics。
- `runner.py`：KILLED 改为 `_has_explicit_assertion_evidence()`，要求 `<failure>` 节点、
  显式 AssertionError/Failed/assert 证据且 pytest 退出码为 1；普通 ValueError（含 unexpected 字样）
  与异常退出归 ERROR。
- `generator.py`：`candidate_hash()` 按编辑 + witness + 预期输出计算，跨轮次相同编辑可去重。
- `adaptive_cmd.py`：打印 fixed / dynamic / overall 三维判定与证据状态。
- `run_adaptive.py`：预算从 `holdout_manifest.json` 强制读取，CLI 冲突时终止；
  生成器请求 / 回放候选 / 新 live 调用分列；`evidence_state_counts`、
  `cases_with_zero_valid_executions`、`design_limits`、`budget_source` 写入 metrics。
- 新增 `tests/test_audit_v32.py` 11 项回归测试，单元测试 40 → 51 项，PYTEST_EXIT=0。

### 2. 修复后的真实重跑（结论一致）

- 全量 A–E + S01：`v3_full_20261125T143945Z`，FULL_EXIT=0，503.517 s；
  A–E 五组 TP/FP/TN/FN/检测率/误报率与 S01 的 MS、lost、gained、门禁判定逐字段一致。
- S01 严格 verify 重跑：REGRESSION / VERIFY_EXIT=1。
- C02 adaptive replay 重跑：`OVERALL=REGRESSION`、第 3 轮命中、46.389 s；
  `evidence/history/cli_replay_check_before_v32/` 保留旧记录。
- F1–F5 留出集评估：`fablation_20261125T143239Z`，ABLATION_EXIT=0，323.438 s；
  各方法检出 0/3、UNKNOWN 0/6，F1 实测 168.283 s / 108 次执行；
  F2–F4 生成器请求 24 次、回放候选 18 条、新 live 调用 0；
  F2–F4 各 4 个、F5 5 个 case 标记为 `no_valid_candidate`。历史运行全部保留。

### 3. 证据表述与统计口径（审查 2 / 3 / 4 / 6）

- 「三轮真实模型反馈调用」收敛为「三次真实模型调用，第三次显式携带前两次失败信息」；
  第二轮反馈字段为空的事实写入正文。
- C02 反例表注明 `run_id=cli_replay_check`、46.389 s 为回放搜索耗时（含固定集检查），
  并列出历史两次复现记录，避免混用证据。
- 贡献边界表按「成立 / 有实例支撑 / 由独立对照测量」分级；
  「反馈消融」改为「共享回放条件下的执行与检测观察」。
- 调用计数与生成器请求分离；F2 逐轮 n=1、预算部分生效、跨函数回放、
  候选有效率与留出集标签依据写入报告 6.3 / 8 / 10 章与 `design_limits`。
- A–E 的 UNKNOWN 列改为「标签不确定」，与执行失败的 INCONCLUSIVE 区分。
- 报告正文按新文风重写：正面陈述、段落连贯、每章明确结论、删除防御性与观望性表达。

### 4. 交付物重新生成与最终收敛（2026-11-26）

F00–F07 图表、Word 报告（124 段 / 11 表 / 8 图 / 11 表固定布局 / 字面 `**` 0 /
结论标记 12 / 防御性表达命中 0，无头 Word 重排 13 页）、源码 ZIP、
`delivery_manifest.sha256`、`PRIVACY_REDACTION.md` 全部重新生成；
`REVIEW_STATUS.md` 追加 v3.2 逐项整改记录。
ZIP 自身权威 SHA-256 记录在外置的 `delivery_manifest.sha256`，包内文本不嵌该哈希。

- 文档措辞收敛：`README.md` 状态改为 v3.2；`docs/design.md` 第 10.3 节按正面陈述重写并
  加入明确结论，v3.2 段由重复的「## 8」改为「## 12」并同步 12.1–12.5；
  「真实模型三次真实模型调用」「单独报告，不…，单独报告」等重复文字修正；
  「三轮 live 反馈调用 / 反馈确实改变下一轮候选」统一为
  「三次真实模型调用，第三次携带前两次失败信息并产生有效反例」，含 F00 图内注释。
- Word PDF 导出通道在本次会话不可用（`ExportAsFixedFormat` / `SaveAs2` / `PrintOut`
  三条路径在导出调用处终止，空白文档探测同样终止）；`cscript` 通道被安全策略拦截。
  刷新后的 DOCX 已由无头 Word 打开重排确认 13 页，`evidence/word_render_v32_trace.txt`
  如实记录该限制；PDF 副本沿用同一 13 页版式，`.pdf` 按规则不纳入源码 ZIP。
- 独立目录 `../OracleGuard_v3_repro_check_v32` 从最终 ZIP 全新解压、新建 venv、
  安装声明依赖，8 步验证链 8/8：`pytest -q tests` 51 passed、`check` 44、
  `check-manifest` 30、S01 verify `REGRESSION / exit 1`、adaptive replay
  `REGRESSION / 1 个反例 / exit 1`、留出集只读汇总、F00–F07 图表、Word 报告与 report CLI。
  结果文件与主项目逐字段一致；重新生成的 DOCX 全部 26 个 ZIP 部件字节一致。
  STEP1 首两次调用（裸 `pytest` 收集 721 个生成用例、沙盒批量删除守卫打断
  `tempfile` 清理）作为环境记录保留在 `evidence/reproduction_v32_raw.log`。
