# hermes-code-agent v0.3.5 设计说明（Spec 前置与评审硬隔离）

## 范围

v0.3.5 基于对 X 帖「谷歌 18 个开源项目」全部短链的解析与重点仓库研读（MIT/Apache 等，工程纪律层面借鉴，不引入其运行时或依赖）。**激活逻辑、配置 schema、301 字符提醒与 13 个运行文件均不变**。

## A–D 四项改动

| 项 | 来源 | 落地文件 | 内容 |
|---|---|---|---|
| A L2/L3 Spec 前置与约束一次定死 | `addyosmani/agent-skills` README + AGENTS.md | `SKILL.md` §2/§3 | L2/L3 编辑前写一句话规格（目标、非目标、可证伪完成判据）并一次确认约束；主 Agent 是编排者，不引入路由 Persona；**L0/L1 明确跳过重流程**，不照搬「1% 就调用 Skill」或 `/build auto` |
| B 独立评审硬隔离 | `google/elephant-goldfish-model` `.cursor-plugin/rules/egm.mdc` | `delegation-policy.md`、`handoff-format.md`、`roles/reviewer-correctness.md` | 评审者只收草稿/目标/SHA + 显式评审上下文，不传父历史、审议过程或先前发现；每个评审者新任务、**不 resume**；等齐再综合；读不到必需文件返回 `INCOMPLETE`（不报 PASS），主 Agent 不代替模拟，缺宿主证据标注 `isolation unverified` |
| C 安全发现人工核验 | `google/mantis` README | `roles/reviewer-correctness.md`、`SKILL.md` Boundaries | 高危安全发现需隔离复现路径与证据；未复现不判误报、复现成功不等于可利用；不对生产/敏感数据/内网跑攻击载荷，不自动修补或作为合并门禁；不安装 Mantis harness |
| D 大产物用引用 + 语义摘要 + 自愈错误 | `ChromeDevTools/chrome-devtools-mcp/docs/design-principles.md`、`google/langextract`、`google/skills` | `verification-proof-bar.md`、`handoff-format.md` | 截图/trace/日志写文件并返回路径 + 一句语义摘要，不内联原始流；每条结论带 `file:line` 或产物出处；失败给出上下文与可执行修复建议；外部 CLI/API 先读实际版本帮助或实时规范 |

## 不采纳

18 个仓库中的运行时/产品绑定项目（ADK、AX、Genkit、Agents CLI、Gemini CLI/API CLI、Stitch Skills、Chrome DevTools MCP、Mantis harness、MCP Toolbox、LangExtract 等）；EGM 的 `readonly: true` / `permissionMode: readonly` frontmatter（Hermes 默认后端无 per-task toolsets/model）；全量强制 Skill 与自主合并。

## 兼容性

- Hermes `>= 1.1.1`（v1.1.1 / v1.1.2 / v1.1.3 上验证）；13 个运行文件；section 301 字符（≤1200）。
- 与 v0.3.4 生产实例兼容；已 pin 的 v0.3.4 不受影响，升级需单独操作。
