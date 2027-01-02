# hermes-code-agent v0.3.2 设计说明（验证协议与按需兼容性审计）

## 范围

v0.3.2 为 Skill/文档层增强，基于对 [cursor/plugins](https://github.com/cursor/plugins) 的深度研读（MIT，工作流层面借鉴，不复制其宿主能力假设）。**激活逻辑、配置 schema、系统提示 section（591 字符）、`__init__.py` 提醒文本与 v0.3.1 全部能力边界均不变**；不新增配置键、不注册 Hook、不改全局 Hermes 设置。

## 四项改进

| 项 | 来源 | 落地文件 | 内容 |
|---|---|---|---|
| A 可证伪验证协议 | `cursor-team-kit/verify-this`、`pstack/figure-it-out` | `SKILL.md` §4、`references/handoff-format.md` | 对 bug 修复与行为/性能声明写明 Claim / Baseline / Treatment / Delta / Verdict（`VERIFIED` / `NOT VERIFIED` / `INCONCLUSIVE`）；`INCONCLUSIVE` 不算通过，不软化负面结果。与 v1.1.2 `checks.runs[].passed && current` 互补：后者证明检查跑过且未过期，前者证明改动前后差异符合预期。 |
| B The Algorithm 与授权不跨轮继承 | `dyl-stack/dyl-mode`、`pstack/figure-it-out` | `SKILL.md` Boundaries、`references/roles/developer.md` | 先质疑/删除，再优化/加速/自动化；用产物核证而非自述；部署、合并、强推、数据删除、外部消息与配置/服务变更的授权仅对当前轮有效，不因之前轮次已同意而延续。 |
| C 按需兼容性审计 | `agent-compatibility` | `references/roles/compatibility-auditor.md`、`SKILL.md`、`delegation-policy.md` | 确定性扫描 / 启动路径 / 验证循环 / 文档可靠性四项独立子 Agent（一项一 brief，不合并成一个 prompt）；分数 `round(0.7*deterministic + 0.3*workflow)`，仅输出单分数 + `Top fixes`；扫描器不可用不视为仓库缺陷。**仅用户明确要求或发布前体检时触发**，不默认启用。 |
| D 发布质量闸门收紧 | `create-plugin` + 本仓库隔离安装实测 | `references/quality-gates.md` | 禁止 `plugin/` 内 `__pycache__` / `*.pyc`（会被 Hermes 安装安全扫描判 `HIGH structural` 阻断社区来源安装）；隔离安装后核对运行文件清单（v0.3.2 共 11 个）。 |

## 明确不照搬

- `ralph-loop` 的 stop hook 自循环：Hermes v1.1.2 无 stop/`followup_message` 续跑接口，且自主循环与用户授权边界冲突。
- `continual-learning` 自动挖掘 transcript 更新 `AGENTS.md`：本插件严禁读生产数据库与会话历史。
- `advisor` 的 `readonly: true` frontmatter / `model` 覆盖：Hermes 默认后端无 per-task toolsets/model；v1.1.2 的 `delegation.worktree_isolation` 只是工作区隔离，不是工具级只读或 OS 沙箱。
- `orchestrate` 云 SDK 与画布渲染器：与轻量本地工作流目标不符。

## 兼容性

- Hermes `>= 1.1.1`（v1.1.1 / v1.1.2 上验证）；11 个运行文件，其中 `skill/references/` 8 份契约文件。
- 与 v0.3.1 生产实例完全兼容；已 pin 的 v0.3.1 不受影响，升级需单独操作。
