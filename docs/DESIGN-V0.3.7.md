# hermes-code-agent v0.3.7 设计说明（评审收敛与审批粒度）

## 范围

v0.3.7 基于对 Anthropic《How the Claude Code team does code review》全文的只读研读（工程纪律层面借鉴，不引入其 CI/发布运行时）。**激活逻辑、配置 schema、301 字符提醒与 13 个运行文件均不变**。

## A–E 五项改动

| 项 | 来源 | 落地文件 | 内容 |
|---|---|---|---|
| A 评审收敛 | "HOW WE MAKE THE REVIEWER BETTER"（59% 重复标记、50+ 轮循环） | `SKILL.md` §6、`delegation-policy.md` | 同一改动评审最多 3 轮，到上限退一步重审方案或问所有者；第 2 轮起只审新 diff；不重复已提 finding；标出 bug 类别并一次修全类 |
| B Finding 三分类与噪声治理 | Layer 2 + `REVIEW.md` 指南 | `handoff-format.md`、`roles/reviewer-correctness.md`、`roles/reviewer-quality.md`、`SKILL.md` §6 | 每条标 `Important \| Nit \| Pre-existing` 且附 `file:line`；纯风格/诊断/清理类不阻断、Agent 流程直接丢弃；Pre-existing 不算本次改动责任；摘要以数量开头，零条直说 `Nothing to fix` |
| C 风险由变更决定 + 审批绑定具体提交 | Layer 5 | `SKILL.md` Boundaries、`delegation-policy.md` | 风险等级由变更内容与触及路径决定，不因执行者是 Agent 降级；AI 自检/批准不替代所有者；部署/合并/强推的批准只对当时具体 commit/SHA 有效，新提交须重新授权；发起任务者对结果负责 |
| D 交付三问 + 源头修复 | Layer 4 PR 模板 + Layer 1 源头修复 | `SKILL.md` §6、`quality-gates.md` | 报告显式写 Testing（实际跑了什么）/ Risk / **How to undo（怎么撤销）**；评审反复出现的同类意见修在 Skill/lint/检查源头 |
| E 事故回归检查集（可选） | "Turn incidents and reverts into an eval set" | `quality-gates.md` | 将真实事故/回滚整理为回归检查条目；评审提示词、工具或模型变化时重新核对；不强制每次执行 |

## 不采纳

零人工合并、bot 填补人工批准位、合并队列、feature flag、灰度 / `latest`+`stable` 发布、一键回滚基础设施、夜间自动修 PR、每晚扫存量代码、`CODEOWNERS`/branch protection、Trusted authors 常驻轻审批路径——依赖 CI/发布/Hook 运行时或与所有者逐项授权制冲突。

## 兼容性

- Hermes `>= 1.1.1`（v1.1.1 / v1.1.2 / v1.1.3 上验证）；13 个运行文件；section 301 字符（≤1200）。
- 与 v0.3.6 生产实例兼容；已 pin 的 v0.3.6 不受影响，升级需单独操作。
