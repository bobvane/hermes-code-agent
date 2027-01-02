# hermes-code-agent v0.3.4 设计说明（验证 Proof bar 与持续学习契约）

## 范围

v0.3.4 基于对 X 帖「通宵软件工厂」及其 7 个开源项目的只读研读（MIT/Apache 等，工程纪律层面借鉴，不引入其运行时或依赖）。**激活逻辑、配置 schema、301 字符提醒与 v0.3.3 的能力边界均不变**；运行文件由 11 增至 13（新增 2 份 `references/` 文件）。

## A–D 四项改动

| 项 | 来源 | 落地文件 | 内容 |
|---|---|---|---|
| A 教训结构化优先 | `poteto/brainmaxxing` (`encode-lessons-in-structure` / `reflect` / `meditate`) | `SKILL.md` Optional notes | 同一条修正写第二遍时先问「能否编码为 Lint/脚本/测试/元数据检查？」能则编码并删除重复文字；路由顺序：结构化机制 → 项目笔记 → Skill 修订 → backlog；笔记须 high-signal / high-frequency / high-impact 至少一项 |
| B 验证 Proof bar | `poteto/verification-skill-example`、`antithesishq/bombadil`、`microsoft/playwright` 的设计模式 | `references/verification-proof-bar.md`、`SKILL.md` §4、参考表 | 三层证据链（`checks` 证明跑过 → 可证伪协议证明前后差异 → Proof bar 证明真实用户路径）；触发+稳定终态同录、副作用证据、健康检查、隔离运行、success/cancel/error/empty/persistence 覆盖、有界破坏性场景；优先 Hermes 原生 `browser_exec`/`desktop_preview`/`computer_use`/ADB；不安装 Playwright/Bombadil，不读数据库/会话历史 |
| C Explorer 与架构六镜头 | `poteto/how` (`SKILL.md` + `critique-rubric.md`) | `roles/explorer.md`、`roles/reviewer-quality.md` | 复杂问题拆 2–4 个不重叠角度、端到端追踪无含糊、记录反直觉点；六镜头（Abstraction Fit / Data Model / Boundary Discipline / Evolution Readiness / Complexity vs Value / Consistency）并入现有 Architect/Minimalist 评审，不另起角色 |
| D 按需 L3 Planner | `poteto/noodle` schedule、`orchestrate` Planner、`poteto/how` 分工 | `references/roles/planner.md`、`SKILL.md`、`delegation-policy.md` | 只拆任务/分配/汇总，不写代码、不编辑、不提交；仅在用户明确要求多阶段编排时加载；仍受检查点门与成本门约束（2 个 Reviewer 默认上限、约 4 次咨询上限） |

## 明确不采纳

无人通宵自动合并、stop/followup 自循环、`ruminate` 历史对话挖掘与 Hook 自动注入、安装 Playwright/Bombadil 依赖或跑无界 fuzz、跨模型 CLI 强制——与所有者逐项授权制、无额外依赖、禁读生产数据库/会话历史等边界冲突。帖子中的 PR 数量与回滚率属未验证社媒数据，不作为设计依据。

## 兼容性

- Hermes `>= 1.1.1`（v1.1.1 / v1.1.2 / v1.1.3 上验证）；13 个运行文件（10 份 `references/`）；section 301 字符（≤1200）。
- 与 v0.3.3 生产实例兼容；已 pin 的 v0.3.3 不受影响，升级需单独操作。
