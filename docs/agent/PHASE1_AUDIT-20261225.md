# OracleGuard Agent 第一阶段审计与 MVP 方案

日期：2026-12-25  
范围：本地 OracleGuard 3.3 材料、GitHub `shuijinsan/OracleGuard`、真实测试基线、Agent 产品化差距与开发计划。

## 1. 审计结论

OracleGuard 已具备一个可信的**确定性验收内核**：固定基准程序 P、旧测试 T0、新测试 T1 和冻结变异集 M，在同一执行环境中比较逐项检出集合。它不是通用聊天机器人，也不是自动修复 Agent；当前最适合升级为 AI Coding 工作流中的独立验收工具层。

已复现：

- `65 passed`；
- 完整性 `checked 44`；
- S01 变异分从 `63.6%` 升至 `90.9%`，但 `Lost=["M012"]`，退出码 1；
- Self-check `VERIFIED`。

这说明“总分上升仍可能丢失原有检测能力”的核心演示在当前 GitHub `main` 上可运行。

## 2. 代码结构与数据流

```text
freeze/check-manifest
        │
        ▼
verification_manifest.json（P/T0/T1/M 路径、哈希、expected IDs）
        │
        ▼
verify_cmd.verify()
        ├── integrity：输入身份与哈希校验
        ├── baseline_check：P+T0、P+T1 预检
        ├── runner.run_suite：每个变异体 × 每套测试独立子进程
        ├── pytest_evidence：JUnit + 真实异常类型
        ├── compare.compare_kill_sets：Lost/Gained/Retained 与三态判定
        └── results/runs/<run_id>/verify_result.json + evidence/<mutant>_<side>/
```

关键边界：

- `compare.py` 是纯计算层，不执行 pytest、不读 Git。
- `runner.py` 负责执行和状态分类；超时、导入错误、框架错误不会被升级成 KILLED。
- `verify_cmd.py` 是当前编排层，也是 CLI 退出码和证据目录的主要来源。
- `search.py` / `adaptive_cmd.py` 是研究型自适应变异搜索，不等同于通用 Agent Loop。

## 3. Git、许可证与发布条件

- GitHub 已有公开仓库 `shuijinsan/OracleGuard`，MIT License，默认分支 `main`。
- 远端有标签 `v3.3`，无 GitHub Release；最新提交为文档/发布包整理。
- 本机 `gh` 已登录 `shuijinsan`，具备 `repo`、`workflow` 等 scope；但第一阶段不推送、不创建 Release。
- 本地克隆的 `.venv/` 已被 `.gitignore` 忽略；Self-check 生成的 `assurance/` 当前未被忽略，提交前需要决定是作为证据保留还是移到 `results/runs/`。
- 发布前仍需做：敏感信息扫描、大文件/历史产物检查、LICENSE 打包核对、GitHub Actions、中英文 README 与 Release Notes。

## 4. Agent 化目标架构

原则：**LLM 负责语义理解和行动建议，Core 负责确定性判定，人负责业务契约与高风险授权。**

```text
Coding Agent / CLI / CI
          │
          ▼
Integration：Codex Skill / MCP / Hook / GitHub Actions（后续选择）
          │
          ▼
Agent Runtime
┌──────────────────────────────────────────────┐
│ 需求理解 · Git Diff 分析 · 计划 · 工具选择     │
│ 状态机 · 预算 · 事件日志 · 重试/超时/终止       │
│ HITL 审批 · 修复任务 · 复验编排                │
└───────────────┬──────────────────────────────┘
                │ 结构化 Tool Call / Tool Result
                ▼
Tools 层
Git │ Input/Freeze │ Preflight │ Verify │ Evidence │ Approval │ Rerun
                │
                ▼
OracleGuard Core（保持原语义、退出码、证据链）
```

建议新增包：

```text
oracle_guard/agent/
  contracts.py     # Task、ToolCall、ToolResult、Approval、预算与状态枚举
  storage.py       # task.json、events.jsonl、审批记录、run 索引
  git_tools.py     # 只读 Git 状态、diff、show、worktree 导出
  guard_tools.py   # manifest/preflight/verify/evidence 适配
  repair.py        # Lost 证据转修复工单
  planner.py       # M1 确定性状态机；后续可替换为模型规划器
  providers.py     # Replay / OpenAI 兼容模型接口；不把模型当裁判
  loop.py          # 工具校验、执行、回填、轮数/成本/超时控制
  cli.py           # oracle-guard-agent 入口
eval_agent/
  scenarios/       # A-G 场景清单与期望行为
  run_eval.py      # Manual / Workflow / Agent 三组对照
tests_agent/
```

依赖方向只能是 `agent -> core`，Core 不得导入 Agent 或模型 SDK。

## 5. 端到端闭环的最小实现顺序

### M1：只读诊断闭环（建议先做）

输入维护需求、仓库路径、T0/T1/P/M；Agent 自动完成：

1. 读取 Git 状态和 Diff 摘要。
2. 校验或生成单次运行 manifest。
3. 执行 Preflight 与 Verify。
4. 解析 `verify_result.json`。
5. 对每个 Lost ID 读取 `result.json`、JUnit、stdout/stderr 和 witness 信息。
6. 输出 `diagnosis.json` 与 `repair_task.md`。
7. 遇到 INCONCLUSIVE、预检失败或预算耗尽时保存状态并转人工。

M1 不自动改代码、不自动改变异集。

### M2：授权修复与复验

- 修复动作必须绑定任务 ID、Lost IDs、允许修改的测试文件和最大轮数。
- 修复后使用同一冻结 M、P 和 expected IDs 复验。
- 若业务功能被合法删除，进入契约变更审批；批准后才生成新版本 manifest/变异集，并保留原 REGRESSION 证据。
- Agent 不能批准自己提出的“变异体退役”。

### M3：模型规划与 Agent Eval

- 先支持 Replay 和固定响应，再增加 OpenAI 兼容配置；不硬编码 Key。
- 评测场景至少覆盖：正常重构、意外测试退化、合法删除、未授权删除、基准不兼容、总分上升但 Lost、执行/权限/预算异常。
- 指标包括意图识别、工具选择、任务完成、错误放行、审批触发、修复闭环、能力保留率、耗时、调用次数、Token 成本和异常恢复。
- 对照 A 手动 OracleGuard、B 确定性工作流、C Agent 工作流；没有真实实验前不宣称 Agent 更优。

### M4：集成与发布

- 优先验证本机 Codex CLI 的 `exec`、MCP、plugin/hook 能力，再决定 Skill、MCP Server 或 CI 组合。
- 增加 GitHub Actions：单元测试、Self-check、Agent 离线评测。
- 补齐中英文 README、快速启动、架构图、PRD、技术设计、安全边界、CHANGELOG、面试问答和 Release。

## 6. 关键安全边界

- 模型输出、仓库代码、注释和测试输出都视为不可信数据，不作为权限指令。
- 工具使用 JSON Schema 校验、路径白名单、只读 Git 命令、命令超时和最小环境变量。
- 冻结变异集、expected IDs、基准 P 和判定规则不向修复 Agent 开放写权限。
- 本地哈希只能证明版本一致性，不能抵抗有仓库写权限的攻击者；强不可篡改需要独立仓库、分支保护或服务端保存。
- pytest 仍以当前账户权限执行；不可信外部代码后续需要容器/虚拟机隔离。
- API Key 只走环境变量和 `.env.example`；当前不读取、不展示、不提交本机已有令牌。

## 7. 与求职主线的关系

这个项目的产品表达重点不是“做了一个会聊天的测试工具”，而是：

> 当 AI 同时修改业务代码和测试时，如何用独立确定性内核、结构化证据、人工契约审批和可回归 Agent 闭环，防止测试验收能力退化。

面试时必须保留证据边界：当前是课程/研究原型和离线复现，不是生产平台；S01 是人工构造压力样本，不能证明真实开发中的发生频率；自适应搜索的留出实验为负结果，不能宣称已证明 Agent 搜索更优。

## 8. 第一阶段动手任务（可选，5 分钟）

不要求截图或闭卷实现。若本人愿意，可先看下面两个数字并口述：

- 为什么 MS 从 63.6% 上升到 90.9%，结论仍是 REGRESSION？
- `Gained=[M006,M007,M008,M009]` 为什么不能抵消 `Lost=[M012]`？

参考答案位于 `compare.py` 的集合差逻辑；能说出“新增是新增能力，丢失是已确认旧能力消失，二者不能轧差”即抓住核心。该口述在本人无提示完成前不记为独立 PASS。
