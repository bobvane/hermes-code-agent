# hermes-code-agent

一个为 Hermes Agent 做的**编程工作流插件**：把 Hermes 已有的编程能力（`/plan`、checkpoints、auto-lint、`hermes verify`、AGENTS.md 分层注入、`delegate_task`）串成默认工作流。以 Claude Code 等领先开源编程客户端的规矩为蓝本。

**两条硬约束**：不改 Hermes 核心；纯插件、只用公开插件接口、可装可卸、卸载零残留。

> English: a pure-plugin coding-workflow harness for Hermes Agent, modeled on Claude Code — wires Hermes' existing capabilities into a default workflow. No core changes, no persistent state.

## 文档

- [`docs/PLAN.md`](docs/PLAN.md) — 唯一基准文档：定位、已定原则、插件设计、配置字段、开发路线、验收标准与风险。

## 状态

调研阶段：开发计划 v1.0（整合多轮评审），尚未开始编码；下一步是先做 M0 契约核实（见 `docs/PLAN.md` §9/§10）。
