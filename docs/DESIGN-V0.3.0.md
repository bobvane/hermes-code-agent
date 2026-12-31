# hermes-code-agent v0.3.0 设计说明

> **v0.3.1 兼容说明**：Hermes v1.1.2 移除了 `delegation.max_cost_usd_per_call` 与 `delegation.max_tasks_per_call`，并新增 `delegation.worktree_isolation`、子 Agent `checks` 回执与压缩后 prompt refresh。下文成本相关表述已按 v1.1.2 修订；详见 `docs/DESIGN-V0.3.1.md`。

## 目标与边界

v0.3.0 是**纯 Skill 层增强**：在保留 v0.2.0 激活机制与配置（`project_roots`、`workflow_enabled`）、插件入口、系统提示 section 与生产兼容性的前提下，把「默认单 Agent、检查点式委派、专家角色契约、结构化 handoff、发布质量闸门」落到可随插件分发的参考文件中。

- 不改 Hermes 核心、全局 SOUL.md、Profile、全局 `skills.auto_load` 或 `trusted_project_dirs`。
- 不新增配置键、不注册 Hook、不读数据库、不访问网络、不创建线程/子进程/临时目录。
- 不修改生产已 pin 的 v0.2.0 实例；本版本只发布 GitHub 仓库与 Release，升级由用户单独决定。
- 普通对话（cwd 不在 `project_roots` 内）不注入 section，零额外 token 成本；Skill 仅在按需加载时占用上下文。

## 设计依据

1. 本仓库 v0.3.0 只读研究（本地报告，未上传）：
   - `RESEARCH-V0.3.0-HERMES-AGENT-ARCHITECTURE.md`
   - `RESEARCH-V0.3.0-PROJECT-CODING-MODE.md`
   - `REPORT-V0.3.0-PROJECT-CONTEXT-ACTIVATION-RESEARCH.md`
   - `REPORT-V0.3.0-PROJECT-WORKSPACE-LIFECYCLE-RESEARCH.md`
2. 公开插件设计对照：[cursor/plugins](https://github.com/cursor/plugins) 的 `advisor`、`orchestrate`、`thermos`、`pstack/poteto-mode`、`create-plugin` 等插件（MIT，工作流与角色契约层面借鉴，不复制其宿主能力假设）。

## 组件（相对 `plugin/`）

| 文件 | 作用 |
|---|---|
| `plugin.yaml` | `version: 0.3.0`，配置 schema 不变 |
| `__init__.py` | 仅更新提醒文本常量（新增一条委派纪律）；路径匹配、异常处理、section id 与 1200 字符上限不变 |
| `skill/SKILL.md` | 保留六部分工作流与 L0–L3；新增 Delegation & specialist roles、Reference files 两节 |
| `skill/references/delegation-policy.md` | 检查点门、成本门、风险→委派矩阵、Hermes v1.1.1 能力矩阵 |
| `skill/references/roles/explorer.md` | 侦察契约（只读为提示词约束） |
| `skill/references/roles/developer.md` | 单一切片实现契约 |
| `skill/references/roles/reviewer-correctness.md` | 仅审 diff 的正确性/安全 rubric |
| `skill/references/roles/reviewer-quality.md` | 仅审 diff 的可维护性 rubric |
| `skill/references/handoff-format.md` | 结构化 handoff 与汇总规则 |
| `skill/references/quality-gates.md` | 发布前质量闸门 |

## 委派策略

- **默认单 Agent**：L0/L1、常规读取、可自行验证的步骤不委派。
- **四个检查点**：重大决策前；同一错误/失败测试两次真实修复仍失败后；宣布完成前（逻辑变更或跨文件改动）；用户明确要求。
- **成本门**：每次 `delegate_task` 前写明预期收益与额外 token/延迟；同一检查点不重复咨询；一次任务超过约四次咨询则拆任务或询问用户。Hermes v1.1.2 提供 `delegation.max_iterations`、`oneshot_max_children`、`max_concurrent_children`、`child_timeout_seconds`、`max_summary_chars` 与父级 `session_estimated_cost_usd` 成本汇总，但**无美元费用硬上限、无跨调用预算、无自动收益判断**（`max_cost_usd_per_call` / `max_tasks_per_call` 已在 v1.1.2 移除），策略规则即预算。
- **最小角色集**：Explorer、Developer、Reviewer（正确性/安全）、Reviewer（可维护性）。L3 高风险改动可并行两位独立 Reviewer；L2 通常单人审查或加强自查即可。

## 契约传递机制（Hermes 原生）

Hermes 加载 Skill 时（v1.1.1 `agent/skill_commands.py` `_build_skill_message`）会注入 `[Skill directory: <绝对路径>]`，并列出 `references/` 下的支持文件；插件 Skill 由 `hermes_cli/plugins_content.py` `register_skill` 就地注册、不复制到 `~/.hermes/skills/`。因此：

- 主 Agent 用绝对路径指针构造子 Agent brief 首行：`Read <absolute-skill-dir>/references/roles/<role>.md before anything else.`；
- 子 Agent 不见父会话历史，brief 必须自带目标、范围、SHA/diff、验证命令与 handoff 格式；
- 角色契约不内联到每条 brief，避免上下文膨胀。

## 能力边界（诚实声明）

| 能力 | Hermes v1.1.1 / v1.1.2 默认后端 |
|---|---|
| 独立子上下文、并行委派、结构化结果 | 原生支持 |
| 子 Agent token/cost 统计（汇总到父 `session_estimated_cost_usd`）、并发与深度限制 | 原生支持 |
| 成本旋钮：`max_iterations`、`oneshot_max_children`、`child_timeout_seconds`、`max_summary_chars` | 原生支持（默认不限/关闭） |
| 美元费用硬上限 `max_cost_usd_per_call`、任务排队上限 `max_tasks_per_call` | **v1.1.2 已移除** |
| per-task `model` / `toolsets` | 不支持 |
| 工具级只读 Reviewer | 不支持（`file` 工具集读写不拆分；角色契约中的 readonly 只是提示词约束） |
| Git worktree 隔离 | **v1.1.2 原生可选** `delegation.worktree_isolation`（默认关闭，仅 git + local backend，非 OS 沙箱） |
| 结构化验证回执 `checks` | **v1.1.2 原生**（`runs[].passed && current`、`files_changed`） |
| 跨调用预算、自动决定委派与否 | 不支持（由本 Skill 规则约束） |

## 与 v0.2.0 兼容性

- 激活条件、配置读法、路径归一与过宽目录保护、section id、1200 字符上限、无状态无 Hook 均不变。
- 提醒文本由 4 条增至 5 条，仍远小于 section 上限；未激活返回空字符串。
- 六部分工作流与 L0–L3 分级原样保留；v0.3.0 只增加委派与契约两节。

## 验证结果（2026-12-31 实测）

- 单元测试：`python3 -m unittest discover -s tests -v` → **30 tests OK**（`hermes_sdk` 不可用时 4 项 SDK 兼容检查自动跳过）；使用 Hermes v1.1.1 runner venv + `PYTHONPATH=/vol1/hermes/hermes-agent` 运行 → **30 tests OK，0 skipped**。涵盖 v0.2.0 激活/路径边界回归、manifest 版本、Skill frontmatter 与章节、7 份参考文件完整性、提示词约束声明、提醒长度与敏感路径检查。
- 真实 SDK 兼容：隔离 `HERMES_HOME` 下 `get_plugin_manager().discover_and_load(force=True)` → `name=hermes-code-agent`、`version=0.3.0`、`enabled=True`、`error=None`、`tools=0 hooks=0 middleware=0 commands=0`；`find_plugin_skill` 指向安装目录内 `skill/SKILL.md`。
- Skill 与参考文件：`skill_view("hermes-code-agent:workflow")` 返回 9,131 字符，`linked_files.references` 列出全部 7 份契约文件；逐份 `skill_view(..., file_path=...)` 均成功读取。
- System Prompt Section：`hermes-code-agent.workflow` **591 字符**（≤1200），含「Delegate deliberately」；cwd 在项目根/子目录 → MATCH，`application` 前缀兄弟/外部/父目录 → EMPTY。
- 隔离生命周期：`plugins install file://<fixture>#plugin --no-deps`、`plugins enable`、`plugins disable`、`plugins remove` 全部通过；安装目录仅含 10 个运行文件（`plugin.yaml`、`__init__.py`、`skill/SKILL.md`、7 份 `references/`），无 `__pycache__`；隔离 home 与夹具源在验证后删除。
- 未验证：完整交互会话中的委派收益与 token 成本、提示冻结/重建后 Skill 契约的实际表现、生产环境升级（生产实例仍 pinned v0.2.0）。
- v0.3.1 修订：仅修改 Skill/参考文档/说明中的能力表述，不改动激活逻辑、配置 schema 与提醒文本；同一套测试另加 v0.3.1 一致性检查后在 v1.1.2 上通过。
