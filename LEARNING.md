# OracleGuard Agent 伴随式学习笔记

> 规则：看懂、助手演示、口述均不等于闭卷实现；只有本人无提示实现、可复核运行或无提示回答后，才升级掌握证据。

## 阶段 1：审计现有 Core，而不是先写 Agent

### 1. 当前在解决什么问题

OracleGuard 要判断的不是“业务代码这次改得对不对”，而是：

> 同一固定基准程序和同一批变异体上，新测试 T1 相对旧测试 T0，是否丢失了原本能杀死的错误样本。

因此 Core 必须确定、可复现、可审计；Agent 的语义理解不能替代 `compare_kill_sets()` 的集合计算。

### 2. 一次验证的数据输入、处理和输出

输入由 manifest 绑定：

- `baseline`：共同基准程序 P；
- `tests.t0` / `tests.t1`：旧、新测试；
- `mutants`：冻结变异 manifest；
- `expected_mutant_ids`：本轮承认的变异体名册。

处理链：

```text
哈希校验 → P+T0/P+T1 预检 → 每个 M 分别由 T0/T1 执行
→ JUnit/退出码/异常类型分类 → KILLED/SURVIVED/ERROR/TIMEOUT
→ Lost/Gained/Retained → 三态决策和退出码
```

输出：

- `verify_result.json`：总分、Lost、Gained、Retained、排除项、决策、耗时；
- `evidence/<mutant>_<side>/result.json`、`junit.xml`、stdout/stderr；
- 退出码 `0/1/2`。

### 3. 对应代码位置

| 知识点 | 文件 |
|---|---|
| 集合差分与三态判定 | `oracle_guard/compare.py` |
| 子进程执行、预检、超时和隔离目录 | `oracle_guard/runner.py` |
| JUnit 异常类型证据 | `oracle_guard/pytest_evidence.py` |
| 哈希与冻结清单 | `oracle_guard/integrity.py` |
| CLI 编排和证据落盘 | `oracle_guard/verify_cmd.py` |
| 发布自检 | `oracle_guard/selfcheck.py` |
| 研究型搜索循环 | `oracle_guard/search.py` |

### 4. Agent 与传统 Workflow 的区别

如果步骤固定为“读 Diff → freeze → preflight → verify → 写报告”，它首先是**确定性工作流**，不是必须让模型动态决策的自主 Agent。

只有当系统需要模型根据需求、Diff、失败证据和预算动态选择下一步工具时，才更接近 Agent。即便如此，工具参数校验、权限、超时、终止条件和最终验收判定仍由程序掌握。

### 5. 成本、收益和局限

- 确定性 Core 的收益是可复现、可测试、可审计；成本是准备 P、T0、T1、M 和处理契约变更较繁琐。
- LLM Agent 的收益是理解自然语言维护需求、解释 Diff 和生成修复建议；成本是 Token、延迟、输出不稳定、提示注入和错误工具调用。
- 有限变异集不能证明绝对无回归；预检失败、功能删除、基准不兼容时应输出 INCONCLUSIVE 或进入人工契约流程，而不是强行给绿。

### 6. 面试可能追问

1. 为什么变异总分上升仍可能报 REGRESSION？
2. 为什么 Gained 不能抵消 Lost？
3. 为什么共同基准 P 不能简单等于最新业务版本 V2？
4. Preflight 失败时为什么不能继续跑变异体？
5. Agent 能不能自动删除失效变异体？为什么？
6. 哈希 manifest 能不能防止有仓库写权限的人篡改证据？
7. 你的 Agent 相比固定 GitHub Actions 工作流，增量价值是什么？如何评测？

### 7. 阶段自检三问

1. 请用“同一考场、同一批错题、两套考卷”解释 P、M、T0、T1 分别是什么。
2. `Lost`、`Gained`、`Retained` 分别是哪两个集合的差或交集？
3. 遇到合法删除功能时，为什么数学上仍可能出现 Lost？正确的人工流程是什么？

当前状态：阶段 1 由助手完成审计和实跑；本人尚未进行闭卷代码实现或无提示复述，不记为独立 PASS。

---

## 阶段 2：M1 工具层、状态机与 Tool Calling

### 1. 这一阶段解决的问题

把原来需要人手动执行的命令和 JSON 证据，包装成 Agent 可以调用、程序可以校验、任务可以恢复的结构化流程。M1 只做“真实验证 + 证据诊断 + 修复工单”，不做自动改代码。

### 2. 主数据流

```text
CLI diagnose
  → 读取 Git 上下文（只读）
  → 启动 oracle_guard verify 子进程
  → 读取 verify_result.json
  → 按 Lost IDs 读取 evidence/<id>_t0/t1/result.json
  → 确定性解释或 DeepSeek 工具循环
  → 写 diagnosis.json / summary.md / repair_task.md / task.json / events.jsonl
```

真实 S01 任务 `og_20261225T084324Z` 的结果是：Core 退出码 1、`REGRESSION`、Lost=`M012`，Agent 状态停在 `AWAITING_REPAIR_AUTHORIZATION`。

### 3. 代码位置

| 知识点 | 文件 |
|---|---|
| 任务状态、预算、证据和用量 Schema | `oracle_guard/agent/contracts.py` |
| JSON/JSONL 持久化 | `oracle_guard/agent/storage.py` |
| 只读 Git 工具 | `oracle_guard/agent/git_tools.py` |
| Core CLI/证据/修复工单适配 | `oracle_guard/agent/guard_tools.py` |
| DeepSeek Tool Calling 与降级 | `oracle_guard/agent/diagnosis_agent.py` |
| Agent 状态机和落盘编排 | `oracle_guard/agent/agent_service.py` |
| 命令行入口 | `oracle_guard/agent/cli.py` |
| 离线测试 | `tests/test_agent_m1.py` |

### 4. Function Calling 在本项目中的准确含义

DeepSeek 不直接执行本地函数。它只返回“想调用的工具名和 JSON 参数”；本项目程序负责：

1. 校验工具名、`mutant_id` 和路径；
2. 执行只读证据函数；
3. 把结果以 `role="tool"` 和对应的 `tool_call_id` 回填；
4. 再请求模型，直到它调用 `submit_diagnosis` 或耗尽预算。

模型提交的摘要和修复步骤只是解释层内容；`decision`、`lost`、`gained`、分数仍由 Core JSON 注入，模型不能改写。

### 5. 成本、收益和局限

- 离线状态机零 Token、可重复测试，适合 CI 和回归测试；缺点是不能理解复杂自然语言意图。
- DeepSeek 能解释 Diff/证据并生成修复建议，但有延迟、Token 成本、JSON 格式错误和提示注入风险，因此必须有参数校验、调用预算、超时和失败降级。
- M1 尚未自动应用修复，也没有真正的人工审批写状态；`AWAITING_REPAIR_AUTHORIZATION` 目前是明确的暂停点，而不是完整审批系统。
- 未配置真实 Key，因此只验证了请求协议和 Fake Tool Loop，未验证线上模型版本、速率、成本和稳定性。

### 6. 面试追问

1. 为什么 Agent CLI 成功退出码和 Core 的回归退出码要分开？
2. 模型调用 `get_mutant_evidence` 时，程序为什么还要校验 `M012` 格式和路径？
3. 模型返回的 Lost 列表和 Core 返回的 Lost 列表冲突时以谁为准？为什么？
4. 工具调用预算、模型调用预算和 Core 执行超时分别防止什么故障？
5. 为什么模型失败后可以降级为规则解释，但不能把 Core 的 `INCONCLUSIVE` 降级成通过？

### 7. 阶段自检三问

1. 请按顺序说出 M1 从 CLI 到 `repair_task.md` 的输入、处理和输出。
2. 一次 Tool Calling 中，`tool_call_id`、assistant 消息和 tool 消息分别起什么作用？
3. 为什么 M1 停在“等待修复授权”，而不是直接让模型修改 T1 后复跑？

当前状态：M1 代码和测试由助手实现，71 项测试通过；本人已在本机配置 Key 并真实运行两次 DeepSeek Tool Calling（`deepseek-flash`，均为 2 次调用、约 3.2k tokens），但尚未独立编码或闭卷复述，不记为独立 PASS。

---

## 阶段 3：M2 授权修复、派生 manifest 与同范围复验

### 1. 这一阶段解决的问题

M1 只能停在“建议修复”。M2 要回答：

> 在不允许模型篡改考场、变异体和及格规则的前提下，如何把一个修复候选纳入可审计流程，并用同一可信基准重新验收？

关键区分是：**T1 是被修复的候选对象，所以它的文件内容和哈希必然变化；P、T0、M、expected IDs 和依赖绑定不能变。**

### 2. 一次修复闭环的数据流

```text
已有 task.json + diagnosis.json + 原始 manifest
  → 校验任务状态、修复轮次和授权参数
  → 复制完整修复候选到 repairs/round_n/candidate_test.py
  → 生成原 T1 与候选 T1 的 unified diff
  → 写 authorization.json
  → 深拷贝原始 manifest，仅替换 tests.t1 路径/哈希并追加 repair_lineage
  → 调用 oracle_guard verify --manifest repair_manifest.json
  → 写 repair_result.json / repair_summary.md
  → 更新 task.json 状态和 events.jsonl
```

### 3. 为什么不直接改原 T1

直接修改 `fixtures/stress/...` 会破坏原始 manifest 的 T1 哈希，也会污染“回归发生时的候选版本”。把修复版本复制到任务目录后：

- 原始 REGRESSION 证据仍可复现；
- 每一轮修复都有独立目录和 diff；
- 派生 manifest 能说明“我从哪个父 manifest、哪一版 T1 修复而来”；
- 后续接入 Codex 时，模型只能产出候选补丁，不能直接覆盖冻结证据。

### 4. 真实 S01 修复逻辑

原 T1 删除了两个二元列表参数用例：

```python
(['one', 'two'], 'one and two')
([1, 'two'], '1 and two')
```

M012 只由这类二元场景杀死，因此 T1 总分提高到 90.9% 仍出现 Lost。修复候选恢复这两个用例，同时保留 M006–M009 对应的新增三元/特殊输入场景。

真实复跑结果：

```text
MS: 63.6% -> 100.0%
Lost: []
M012: T0 KILLED -> repaired T1 KILLED
Gained: M006-M009 保留
Decision: NO_OBSERVED_REGRESSION
```

### 5. 面试追问

1. 修复后 T1 哈希变了，为什么还能叫“同一范围复验”？哪些字段必须不变？
2. `repair.diff`、`authorization.json` 和 `repair_manifest.json` 分别解决什么审计问题？
3. 为什么修复轮次需要预算？超过预算后为什么应转人工而不是继续让模型试？
4. 如果业务确认某个旧行为就是要删除，M2 的“恢复测试”为什么不适用？正确流程应新增什么审批和版本血缘？
5. 本地授权文件能否防止伪造授权？要做成团队产品还缺哪些身份、权限和不可篡改审计能力？

当前状态：M2 代码、受控修复候选、测试和真实 S01 复验由助手执行；全量 `73 passed`。本人发出“先继续吧”作为本轮本地授权，但尚未独立实现 M2 或闭卷回答上述问题，不记为编码 PASS。

---

## 阶段 4：可展示产品化收口（本地控制台与一键 Demo）

### 1. 这一阶段解决的问题

评审者不应先读 JSON、记长命令或手动找任务目录。产品化收口要把已有确定性内核和 Agent 状态机包装成“启动即可看见、点击即可演示、每步都有证据”的界面。

### 2. 实现取舍

- 使用 Python 标准库 `ThreadingHTTPServer`，不引入 Node、React、Docker 或数据库，降低克隆后的运行成本。
- 控制台只绑定 `127.0.0.1`，不默认暴露到局域网；它是本地单用户演示工具，不是多用户 Web 服务。
- 页面操作仍调用既有 `run_diagnosis()` 和 `apply_authorized_repair()`，没有在前端复制判定逻辑。
- 一键 Demo 只内置支持 S01/M012；其他 Lost 场景返回工单路径，不把固定样例伪装成通用自动修复。
- 按本人要求，本阶段不接入 Codex。

### 3. 可观察产物

```text
setup.bat / run_demo.bat / start_dashboard.bat
START_HERE.md
oracle_guard/agent/web.py
oracle_guard/agent/demo_service.py
tests/test_agent_web.py
```

真实一键任务 `og_20261225T103416Z` 从 `AWAITING_REPAIR_AUTHORIZATION` 走到 `REPAIR_VERIFIED`；最终全量 `78 passed`。

### 4. 面试表达重点

这不是“做了一个好看页面”，而是把 Agent 产品的关键交互显性化：

1. 用户能提交验收任务并看到 Core 的权威结果；
2. Lost、Gained、证据和模型解释分层展示，模型不能覆盖确定性判定；
3. 修复是显式授权动作，且保留 diff、授权、派生 manifest 和复跑证据；
4. 演示路径短、依赖少、可离线重复，适合现场展示和代码审查。

### 5. 仍需诚实说明的边界

- 控制台没有登录、多人权限或远程部署安全加固。
- 一键修复是预置候选，不是模型自主生成任意补丁。
- 没有真实用户访谈、上线流量或商业收益；不能写成已落地生产系统。
- 未做 GitHub Release、push 或公开发布。

当前状态：阶段 4 由助手实现并真实运行；本人尚未独立编码或闭卷复述，不记为编码 PASS。
