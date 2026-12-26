# hermes-code-agent 开发计划（v2.0 轻量基线）

> 状态：**v2.0 轻量基线（已发布 v0.1.0）+ v0.2.0 工作流增强（阶段五发布准备评估完成、阶段六发布前文本修订完成；等待发布审核，尚未提交/发布）**；取代 v1.26 平台化设计（历史设计稿见 `docs/DESIGN-DRAFT.md`，当前实现说明见 `docs/DESIGN.md`）。目标基线 **Hermes v1.1.1**（`hermes_sdk` 0.1.0-beta）。
>
> 收敛原则：**实用优先、最小复杂度**。交付一个真正好用的 Hermes Skill/插件，不另造运行体系、不重复实现 Hermes 原生能力、安装简单、卸载干净、不改 Hermes 核心、不影响宿主/Gateway/Docker/网络。

## 1. 交付目标与验收标准

交付物：仓库中的 Hermes 插件包 `plugin/`（`plugin.yaml` + `__init__.py` + 捆绑 Skill `skill/SKILL.md`），给 Hermes 的软件工程会话提供「工作流规则集 + 按项目启用的轻量纪律提醒」。

验收标准（满足即通过）：

1. **官方机制**：`plugin.yaml` 经 `hermes plugins validate` 通过；只用 `hermes_sdk` 公开接口（`Plugin.skill`、`Plugin.system_prompt_section`、`PromptSession.cwd`、`services.settings.get`）；安装/启用/禁用/卸载全走 `hermes plugins …` 官方命令。
2. **安装简单**：一条 `plugins install` + 一条 `plugins enable`；**零第三方依赖**、无独立服务/守护进程、无额外配置文件、无数据库访问、无网络访问。
3. **卸载干净**：`plugins remove` 后插件目录/`.install-metadata.json` 条目/配置条目消失；不写 `plugin-data`；**不创建线程/子进程/定时器/临时目录**，无运行中资源需回收；宿主锁文件与 T0/T1 语义如实写进 README（不宣称文件系统零残留）。
4. **文件位置**：插件包位于 `plugin/` 子目录，文档位于 `docs/`，二者分离（Hermes 只安装/扫描 `plugin/`）。
5. **不破坏现有环境**：不改 Hermes 核心源码、不改真实 `config.yaml`/`.env`、不触碰真实 Gateway/宿主/Docker/网络/其他服务。
6. **可靠、一致**：文档与行为一致；配置非法时降级为「不激活/不注入」，不抛错、不影响回合。

## 2. 范围（MVP：2 个行为 + 1 个 Skill）

| 组件 | 行为 | 实现方式（公开接口） |
|---|---|---|
| ① 捆绑 Skill `skill/SKILL.md` | 工作流规则集：理解任务 → 先计划 → 小步修改 → **用项目已有命令真实验证**（无命令/未验证就如实说明）→ 汇报结果；不越权、不替用户改全局配置 | `plugin.skill("workflow", "skill/SKILL.md")`（底层沿用 Hermes 官方 skill 机制；不新增加载体系） |
| ② 纪律提醒（system prompt section） | 当 `workflow_enabled=true` 且当前会话 cwd（`PromptSession.cwd`）位于 `project_roots` 中任一目录（含子目录）内时，在系统提示里加一段很短的纪律提醒；否则返回空串 | `plugin.system_prompt_section("hermes-code-agent.workflow", renderer, max_chars=1200)`；renderer 为 `(session, services) -> str`，只做内存计算，**无 I/O、无子进程**；每会话冻结一次（宿主原生行为） |
| ③ 配置读取 | 只读 `services.settings.get("project_roots" / "workflow_enabled", default)`；**插件不写配置** | 单段键（F-06）；schema 校验类型 |

**明确不做自动测试执行**：不注册 `pre_verify`，不 `Popen`，不管理进程组/超时/回收，不创建临时 HOME/TMPDIR，不做文件指纹/stale/状态机/回灌。验证由模型按 Skill 执行用户项目已有的测试命令；Hermes 自带 `verify_on_stop`/`verify_guidance` 等能力保持原样（插件不读取、不启用、不代改全局配置）。

## 3. 从 v1.26 删除的内容（收敛对照）

| 旧设计（v1.26） | 处置 | 理由 |
|---|---|---|
| **E-1 / E-1b**（只读 `persistence_assembly` / `projects.db` / `state.db` 的会话→项目绑定） | **删除**；不再作为开发前提或待批项 | 非公开数据层耦合且未获批准；MVP 用显式配置 `project_roots`（cwd 路径归属）替代 |
| 自定义同步验证执行器（`pre_verify` 内执行测试命令、超时杀进程组、临时 HOME/TMPDIR、256KB 输出、指纹/stale/not_run 状态机、`attempt` 回灌、`max_repair_rounds`） | **删除** | 与 Hermes 原生 verify 能力重叠；F-05（钩子超时不取消回调）使进程回收复杂度/风险高，非 MVP 必需 |
| 后台 leader 回收线程、`LeaderRecord` 状态机、`budget_insufficient`、项目单飞锁、`leader_reap_*` 诊断 | **删除** | 随执行器一并删除；本插件不再创建子进程/线程 |
| `autotest_enabled`/`autotest_commands`/`autotest_timeout_seconds`/`autotest_max_repair_rounds`/`advisor_enabled`/`workflow_level` | **删除** | 只需 `project_roots` + `workflow_enabled` 两项配置 |
| 斜杠命令、CLI 子命令、配置体检（advisor）、`/context` 集成、`post_message` 通知 | **后置（不做）** | 非 MVP 必需，增加代码面与宿主耦合面 |
| 插件写入/清理 `.hermes/code-agent/*.md`、指纹、卸载重试登记 | **删除** | 插件不写任何项目/系统文件；任务记录由模型按 Skill 可选维护 |
| M0 50 项契约清单、A/B/C/D 分类、Go/No-Go 实验 | **终止** | 已有实测证据（`docs/m0/REPORT-01…06` 等）足够支撑 MVP；实现前确认项已完成（§7） |
| `--force`/marker/Windows pending-delete 等边缘研究 | **不再展开** | 与 MVP 行为无关；已知事实保留在 `docs/m0/` 与 `docs/DESIGN-DRAFT.md` |

## 4. 复用的 Hermes 原生能力（不重复实现）

| 原生能力 | 已有证据 | 本插件如何使用 |
|---|---|---|
| AGENTS.md 原生注入（目录链、override、类型优先级、缓存） | `docs/m0/REPORT-06-AGENTS-INJECTION.md` | 完全依赖原生；插件**不解析、不注入** AGENTS.md |
| Skill 机制（`Plugin.skill` → `ctx.register_skill`） | `docs/m0/REPORT-01…06`、`docs/REPORT-PHASE1.1-API-VERIFICATION.md` | 捆绑 `skill/SKILL.md`，用官方 skill 列表呈现（`hermes-code-agent:workflow`） |
| 系统提示 section（`Plugin.system_prompt_section` → `register_system_prompt_section`，`position` 仅 `after_memory`） | `docs/REPORT-PHASE1.1-API-VERIFICATION.md`、REPORT-06（section 在 AGENTS 之后） | 注入一段短纪律；renderer 使用 `PromptSession.cwd` |
| 配置读取 + `config_schema` 单段键 | `docs/m0/REPORT-03-CONFIG-SCHEMA.md`（F-06） | `project_roots` / `workflow_enabled` |
| 会话 cwd 与解析链 | REPORT-06（`resolve_context_cwd`/TERMINAL_CWD） | 判断是否落在 `project_roots` 内 |
| 安装/启用/禁用/卸载/validate 与 T0/T1 卸载语义、宿主更新锁 | `docs/m0/REPORT-01/04/05`、`docs/REPORT-PHASE3.1-INSTALL-SOURCE.md` | README 用法与已知边界 |
| Hermes 原生 verify/`verify_on_stop` | 保持原样 | 不重复实现；由用户/模型按原样使用 |

## 5. 配置（v2.0：2 项，单段键）

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `project_roots` | `list[str]` | `[]` | 具体项目根目录的绝对路径列表；会话 cwd 等于或位于某根目录之下（含子目录）→ 激活；空列表 = 不激活；非 list / 非绝对路径 / 不存在目录项被忽略 |
| `workflow_enabled` | `bool` | `true` | 是否注入工作流纪律 section（Skill 仍可手动 `skill_view`） |

- `config_schema`：`project_roots: {type: list, default: []}`、`workflow_enabled: {type: bool, default: true}`（**单段键**，F-06：点号键与嵌套 settings 校验错位）。
- 存储位置：Hermes 自己的 `plugins.entries.hermes-code-agent.settings`（`hermes plugins config hermes-code-agent` 编辑）；插件只读，不写配置、不写 `plugin-data`。
- 路径比较前做 `expanduser`/`abspath`/`realpath`/`normcase` 归一；用 `os.path.commonpath` 做路径边界判断（非字符串前缀）；`/`、顶层目录、`$HOME` 及其祖先等过宽目录被忽略（仅误配置护栏，不是安全边界）。
- `choices` 不是校验；`secret` 仅按 str 校验——v2.0 无此类键。

## 6. 文件布局（公开仓库）

```
.
├── plugin/                    # 可安装的插件包（仅此目录会被 Hermes 扫描/安装）
│   ├── plugin.yaml            # manifest：name、version、description、requires_hermes、config_schema
│   ├── __init__.py            # hermes_sdk 入口：plugin = Plugin()；plugin.skill + plugin.system_prompt_section
│   └── skill/SKILL.md         # 工作流规则集
├── README.md                  # 安装/配置/卸载/已知边界
├── LICENSE                    # MIT
└── docs/                      # 本计划、设计说明、历史设计稿、核实与阶段报告（不进入插件包）
```

- 单文件插件（`__init__.py` 约 115 行）；不建子包、不建状态文件、不建 CLI。
- **插件包与仓库文档分离**：Hermes 的插件安全扫描会遍历整个插件目录（含 `.md` 文档）；把 `docs/` 留在仓库根、只安装 `plugin/` 子目录，避免历史报告/开发文档中的命令片段触发安全扫描误报，也避免非运行文件进入插件包。安装用子目录形式：`bobvane/hermes-code-agent/plugin`。
- 版本 `requires_hermes: ">=1.1.1"`（以 v1.1.1 实测为基线）。
- 单元测试属于本地开发验证，不随插件安装、也不在公开仓库中分发。

## 7. 实现前确认项（已完成）

1. **Skill 注册**：`Plugin.skill("workflow", "skill/SKILL.md")` 在 v1.1.1 可用；真实 SDK 下 `Skill.resolve` 解析到包内文件；模型可经 `skills_list`/`<available_skills>` 发现并通过 `skill_view` 加载。
2. **session cwd + section**：SDK 的 `system_prompt_section` renderer 接收 `PromptSession`（含 `cwd`，来自宿主 `resolve_context_cwd`）与 `Services`；不使用 `ctx.session_cwd()`；section 每会话渲染一次并冻结（宿主原生行为）。
3. **冒烟**：`hermes plugins validate`（含 `--require-sdk`）与 `manifest --check` 通过；在隔离 `HERMES_HOME` 中完成 `install → enable → skills_list/skill_view → 提示渲染 → disable → remove` 验证（见 `docs/REPORT-PHASE4-LIFECYCLE-TEST.md`）。

其余（config_schema 单段键、AGENTS.md、卸载 T0/T1、宿主锁）已有实测证据，不重复实验。

## 8. 安装 / 卸载 / 配置

```bash
# 安装（插件包在仓库 plugin/ 子目录）
hermes plugins install bobvane/hermes-code-agent/plugin --no-deps
hermes plugins enable hermes-code-agent

# 配置（在 Hermes 配置的 plugins.entries.hermes-code-agent.settings 下）
#   project_roots: ["/path/to/project"]
#   workflow_enabled: true
hermes plugins config hermes-code-agent

# 卸载
hermes plugins disable hermes-code-agent
hermes plugins remove hermes-code-agent
```

**已知边界（照实写，不夸大）**：`plugins remove` 完成磁盘卸载（T0）；运行中 Gateway 的旧模块要等 Gateway 重新加载插件（重启或 `reload-plugins` 控制请求）后才卸载（T1）。宿主 `cache/plugin-update-locks/hermes-code-agent.lock` 不属插件残留、插件不删。`--no-deps` 只跳过插件自身依赖同意；全新 `HERMES_HOME` 首次运行/首次 `enable` 可能触发 Hermes 自身依赖同步与默认插件安装（需网络，可能较慢）；本插件自身无额外 Python 依赖、不创建任何子进程/线程/临时目录，无 `plugin-data`。

## 9. 里程碑

- **P1 实现（完成）**：`plugin.yaml` + `__init__.py` + `skill/SKILL.md`；本地单元测试。
- **P2 静态与本地验证（完成）**：`hermes plugins validate`（含 `--require-sdk`）、`manifest --check`、安全扫描 safe、24 项单元/真实 SDK 兼容测试。
- **P3 生命周期验证与文档（完成）**：隔离 `HERMES_HOME` 中完成安装/启用/Skill 加载/提示渲染/禁用/卸载验证；README、PLAN、DESIGN 与脱敏后的核实报告定稿。
- 尚未验证（发布后跟踪）：长驻 Gateway 进程内运行时卸载（T1）、完整交互会话中的提示冻结/重建、GitHub `update`；`hermes_sdk` 0.1.0-beta 随 Hermes 升级需重新验证。
- 不设自动测试执行器、不设数据库绑定、不设多阶段平台化路线。

## 10. 风险与边界（MVP 视角）

- **宿主权限**：插件运行权限由 Hermes 宿主环境决定；插件自身不创建子进程/线程、不写系统或项目文件、不读凭据/数据库、不访问网络；只读配置、计算路径归属、返回提示文本——即便代码出错也只影响提示文本，不影响宿主服务。插件**不是安全沙箱**，不提供 OS 级隔离。
- **不做额外隔离**：沿用 Hermes 现有运行方式；只有出现具体风险且无更简单办法时再讨论。
- **E-1/E-1b 不再存在**：本版不读取 `projects.db`/`state.db`，无待批例外。
- **卸载语义**：T0/T1 与宿主锁边界按 `docs/m0/REPORT-04`/`REPORT-05` 如实说明。
- **扩展（如自动跑测试）**：若将来要做，须单独立项评审（钩子超时/进程回收/清理风险，见 `docs/DESIGN-DRAFT.md`）。

## 11. 文档

- `docs/PLAN.md` — 本开发计划（v2.0 轻量基线）。
- `docs/DESIGN.md` — 公开设计说明（当前实现）。
- `docs/DESIGN-DRAFT.md` — v1.26 历史设计草稿（保留设计决策与取舍依据，已被 v2.0 取代）。
- `docs/m0/REPORT-01…06` — Hermes v1.1.1 契约与行为核实报告（已脱敏）。
- `docs/REPORT-PHASE0-LIGHTWEIGHT-BASELINE.md` — 轻量化基线调整报告。
- `docs/REPORT-PHASE1.1-API-VERIFICATION.md` — Hermes SDK API 只读核实与三方案比较。
- `docs/REPORT-PHASE2-IMPLEMENTATION.md` — 最小 SDK 插件实现报告。
- `docs/REPORT-PHASE3-CODE-AUDIT.md` — 代码审计与静态验证报告。
- `docs/REPORT-PHASE3.1-INSTALL-SOURCE.md` — 子目录安装机制只读核实报告。
- `docs/REPORT-PHASE4-LIFECYCLE-TEST.md` — 受控环境真实生命周期验证报告。

## 12. v0.2.0 迭代（工作流增强，等待发布审核）

- **目标**：让 v0.1.0 的提醒转化为可执行的工程行为——理解项目、定位根因、审查交付；不增加插件基础设施。
- **范围内**：`plugin/skill/SKILL.md` 六部分决策规则（Project Recon / Plan & Scope / Impact & Small Changes / Verification & Regression / Debug & Root Cause / Review & Report）；提醒升级为 4 条（约 437 字符，≤450）；`plugin.yaml` 版本 `0.2.0`；README/DESIGN/PLAN 与测试断言。`plugin/__init__.py` 仅提醒文本常量变化，控制流不变。
- **原生能力路由**：按条件引用当前环境可用的 `systematic-debugging`、`requesting-code-review`、`test-driven-development`、`codebase-inspection` 及原生 `/plan`、`todo_list`、`search_files`、`delegate_task`；不可用/加载失败时回退内置步骤，不阻塞。
- **复杂度分级**：L0 只读/问答不执行流程；L1 小改动轻量自查；L2 非平凡改动走完整流程，按风险决定是否独立 reviewer；L3 先 `/plan` 拆分并继承完整流程，与 L2 重叠时按 L3 处理。
- **明确不做**：新配置键、Hook、线程、子进程、网络、依赖、数据库访问、自动执行器、多 Agent 编排、修改 `verify_on_stop`/`checkpoints` 等全局配置、删除 `.hermes/code-agent/` 可选笔记。
- **里程碑**：阶段一现状评估（完成）；阶段二详细设计（完成）；阶段三本地实现、测试与报告（审核通过）；阶段四隔离安装与生命周期验证（通过并关闭）；阶段五发布准备评估（完成）；阶段六发布前文本修订（完成）；当前等待发布审核，尚未提交、尚未发布；后续 Git 提交、Tag/Release 与生产升级需另行授权。
- **自用观察**：后续只使用会话内可见信息、项目 Git/测试/CI 产物、文本日志、用户反馈与手写记录；**禁止读取任何生产数据库**。
