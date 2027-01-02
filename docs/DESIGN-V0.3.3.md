# hermes-code-agent v0.3.3 设计说明（评审契约与激活指针收敛）

## 范围

v0.3.3 基于对 [poteto/noodle](https://github.com/poteto/noodle) 的只读研读（MIT，评审与 Skill 纪律层面借鉴，不引入其 Go 运行时）。**激活逻辑、配置 schema、11 个运行文件与 v0.3.2 的能力边界不变**；系统提示 section 由 591 字符收敛为 301 字符（渲染后）激活指针。

## A–E 五项改动

| 项 | 来源 | 落地文件 | 内容 |
|---|---|---|---|
| A 对抗式评审契约 | `adversarial-review` SKILL.md + lenses/verdict-format | `roles/reviewer-correctness.md`、`handoff-format.md`、`delegation-policy.md`、`SKILL.md` | 先陈述作者意图；Skeptic/Architect/Minimalist 镜头；按 diff 规模选评审人数（小 0–1、中 1–2、大 2 为默认上限）；`PASS \| CONTESTED \| REJECT` + 严重度编号 Findings + `What Went Well` + 主 Agent **Lead Judgment**（逐条 accept/reject，点出误报与过度延伸）。跨模型 CLI 硬约束不照搬（Hermes 无 per-task model） |
| B 有序质量闸门 | `quality` SKILL.md | `roles/reviewer-quality.md` | 五步顺序：Scope Check（`git diff --stat` / `checks.files_changed` 对照范围）→ Code Quality → Principle Compliance → Test Evidence → Runtime Verification；任一高危立即早拒；风格小问题分流不阻断；「It compiles is not verification」 |
| C1 Skill 撰写自检 | `thinking-in-noodle.md`、`skill-authoring.md` | `quality-gates.md` | 一 Skill 一职责（触发条件出现多个「并且」即拆分）；知识/触发分离；具体写流程、宽松写实现并写出理由；SKILL.md <500 行、细节入 `references/` |
| C2 激活指针收敛 | 三层上下文预算思想 | `plugin/__init__.py`、`SKILL.md`、`README.md` | 591→302 字符，改为「Project coding mode active + `skill_view` 指针 + 默认单 Agent + 授权按轮」；详细规则只在 Skill 与 `references/` 按需加载，减少每个项目会话常驻提示词 |
| D 可选笔记耐久性 | `brain` SKILL.md | `SKILL.md` Optional notes | 耐久性测试（是否有助于不同任务）、一主题一文件、稳定事实、删除过时/合并重叠、禁密钥与一次性信息；**明确排除 `ruminate` 历史对话挖掘** |
| E 信任档位描述 | `concepts/modes.md` | `SKILL.md` Boundaries | 高风险/不可逆动作默认手动档，须当前轮明确授权；可逆低风险按项目常规推进；纯提示词纪律，不实现模式开关或门禁 |

## 不照搬

Go loop、`mise.json`/`orders.json` 状态机、`stage_yield`、`noodle worktree` CLI、跨模型 CLI 强制、`brainmaxxing` 历史挖掘、完全自主不询问、自动合并——详见本地只读报告 `docs/REPORT-NOODLE-STUDY.md`（未上传）。

## 兼容性

- Hermes `>= 1.1.1`（v1.1.1 / v1.1.2 / v1.1.3 上验证）；11 个运行文件；section 302 字符（≤1200）。
- 与 v0.3.2 生产实例兼容；已 pin 的 v0.3.2 不受影响，升级需单独操作。
