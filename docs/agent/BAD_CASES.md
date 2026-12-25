# OracleGuard Bad Case 与异常样本库

## B001：总分上升但关键检出丢失（S01 M012）

- 输入：`natural_list(["a", "b"])`。
- 正确行为：输出 `a and b`。
- 错误变异行为：输出 `b and b`。
- T0：`KILLED`，8 tests、2 failures，断言包含 `'two and two' == 'one and two'`。
- 压力 T1：`SURVIVED`，10 tests、0 failures。
- 表面分数：`63.64% → 90.91%`。
- Core 结论：`REGRESSION`，Lost=`[M012]`；M006–M009 Gained 不抵消 Lost。
- 修复：恢复两个二元列表参数用例，保留新增场景；修复候选 `fixtures/repairs/S01_M012_repaired_candidate.py`。
- 复验：`og_20261225T103416Z/repairs/round_1` 为 `NO_OBSERVED_REGRESSION`。

## B002：覆盖率 100% 仍丢失边界检错（ShippingCalc 归档）

- 历史样本：17 个冻结错误，旧测试 17/17 检出，新测试 14/17。
- Lost：M14、M15、M17。
- 相关边界：None 金额、空字符串金额、空字符串重量。
- 原生测试：旧 48/48、新 42/42 通过；行/分支覆盖均为 100%。
- 复核：归档记录为 34 次独立 pytest 一致。
- 边界：本轮未重新执行完整 ShippingCalc，结论来自 `README.zh-CN.md`、`research/shipping/pytest-matrix.json` 和 `experiments/shipping/`。

## B003：发布自检把 Agent 测试误算进 Core 契约

- 现象：Core 全量测试增加到 78/79/84 项后，`self-check` 仍硬编码要求恰好 65 个 testcase，返回 `NOT_VERIFIED`。
- 根因：发布自检范围与开发分支全量测试范围混用。
- 修复：固定 6 个 Core 测试文件和 `EXPECTED_CORE_TEST_COUNT=65`，新增 `tests/test_release_scope.py` 防止 Agent 测试混入；更新 `selfcheck.py` 哈希绑定。
- 结果：`self-check=VERIFIED`，全量 pytest 另行统计。

## B004：verify 超时

- 触发：pytest 子进程超过预算。
- Core/适配行为：runner 可产生 `TIMEOUT`；Agent 子进程层写入 `verify.timeout.log` 并返回超时错误。
- 任务状态：诊断或修复轮为 `FAILED`，事件为 `verify_timeout` / `repair_failed`。
- 禁止事项：不能把超时计为 `SURVIVED` 或 `KILLED`。

## B005：verify_result.json 缺失或 JSON 损坏

- 触发：Core 异常退出、结果文件被截断或写入非 JSON。
- 修复前问题：Agent 只提示“without verify_result.json”，缺少解析原因和日志入口。
- 当前行为：`result_error` 记录 JSONDecodeError；任务 `FAILED`，事件 `verify_failed`，Web 展示 stdout/stderr。

## B006：基线预检失败

- 触发：未变异基线下 T0/T1 无法收集、有 error、失败、跳过或非零退出。
- Core 行为：`verify_cmd` 写 `run_manifest.json`，decision=`INCONCLUSIVE`，reason=`baseline_preflight`，不进入变异矩阵。
- Agent 行为：适配层回退读取 `run_manifest.json`，状态进入 `NEEDS_HUMAN`，页面展示 T0/T1 tests/errors/exit code。

## B007：JUnit XML 损坏

- 触发：pytest 输出的 XML 被截断或格式错误。
- Core 行为：不把异常 XML 当成 KILL；样本状态为 `INCONCLUSIVE` 或相应 ERROR。
- 证据：逐项 `result.json` 新增 `junit_error`，Agent 证据接口和矩阵详情可展示解析错误。

## B008：Manifest 哈希或样本集合不一致

- 触发：baseline、T0/T1、mutants、函数哈希、expected IDs 或变异代码哈希变化。
- Core 行为：完整性校验失败时拒绝比较，返回 `INCONCLUSIVE` 或 CLI 退出码 2。
- Agent/Web：静态预检接口和“哈希校验”按钮返回 failures；完整 verify 会再次校验。

## B009：模型不可用或输出不可信

- 触发：未配置 Key、网络/模型错误、工具参数错误或模型未按 schema 提交。
- 当前策略：M1 可降级为离线规则解释；Core 判定不依赖模型。
- 未完成：统一工具注册表、结构化重试、非法工具参数计数和模型 Eval 批量报告仍需加强。
