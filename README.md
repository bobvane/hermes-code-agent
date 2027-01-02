# hermes-code-agent

给 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 的**轻量软件工程工作流插件**：一个捆绑 Skill + 一段按项目目录启用的系统提示提醒。只用 Hermes 官方插件/Skill 机制，不改 Hermes 核心、不启动后台服务、不执行命令、不访问网络或数据库。

- 插件版本：`0.3.7`
- 要求 Hermes：`>= 1.1.1`（在 Hermes v1.1.1 / v1.1.2 / v1.1.3 上验证）
- 许可证：[MIT](LICENSE)

## 功能

1. **捆绑 Skill**（`hermes-code-agent:workflow`）：六部分决策规则——理解项目（而不只是任务）→ 计划与范围 → 影响面与小步修改 → 真实验证与回归 → 根因 Debug（先复现/定位，再最小修复）→ 独立视角 Review 与如实汇报；按风险分级（L0–L3）控制流程开销，并路由到 Hermes 原生技能（不可用时回退内置步骤）。
2. **检查点式委派与专家契约（v0.3.0 起）**：默认单 Agent；仅在「重大决策前、同一问题两次修复失败后、宣布完成前、用户明确要求」四个检查点，且预期收益超过额外 token 成本时，才考虑委派。Skill 附带 `references/` 契约文件：委派策略、Explorer / Developer / 两类独立 Reviewer（正确性安全 + 可维护性）、结构化 handoff 与发布质量闸门。L3 高风险改动可并行运行两位独立 Reviewer，先独立审计再汇总去重。v0.3.3 进一步引入按 diff 规模选评审人数、Skeptic/Architect/Minimalist 镜头、`PASS | CONTESTED | REJECT` 裁定与 Lead Judgment，以及有序五步质量闸门（高危早拒、范围检查）。v0.3.4 增加 `references/verification-proof-bar.md`（真实用户路径 + 触发/稳定终态同录 + 副作用证据 + 健康检查/隔离运行 + 成功/取消/错误/空态/持久化路径覆盖）、「重复教训结构化优先」路由、Explorer 复杂问题 2–4 角度与架构六镜头、以及按需 L3「主管只规划不写代码」契约。v0.3.5 增加 L2/L3 Spec 前置与「约束一次定死」、独立评审硬隔离（无父历史/无先前发现/新任务不 resume/INCOMPLETE 语义）、安全发现隔离复现与人工核验、以及「大产物用引用 + 语义摘要 + 自愈错误 + 出处溯源」。v0.3.6 增加目标复述与一次一问、间接证据黑名单与「先怀疑观测方法」、两次修复失败先检验共用前提、决策原则归因与 Agent 文本审计、以及可选的 Skill 盲测评估。v0.3.7 增加评审收敛（3 轮上限/只审新 diff/不重复/按类修全）、Finding 三分类与噪声治理（`Important | Nit | Pre-existing` + 计数式摘要）、风险由变更决定与审批绑定具体提交、交付三问（Testing / Risk / How to undo）与事故回归检查集。v0.3.2 另提供**按需启用**的仓库兼容性审计角色（确定性扫描 / 启动 / 验证循环 / 文档可靠性四分片），仅用户明确要求或发布前体检时触发。v0.3.2 起还有可证伪验证协议（`VERIFIED / NOT VERIFIED / INCONCLUSIVE`，基线/处理对照）与「授权不跨轮继承」硬边界；v0.3.3 增加「高风险动作默认手动档」的信任档位描述与可选项目笔记耐久性规则。
3. **按项目启用的提醒（v0.3.3 收敛为激活指针）**：当会话工作目录位于 `project_roots` 中某个项目根目录（含其子目录）内时，在系统提示中加入一段 302 字符原文（渲染后 301 字符）激活声明（指向 `skill_view("hermes-code-agent:workflow")` + 默认单 Agent / 授权按轮边界）；其他目录不注入。详细六部分工作流、L0–L3 分级与角色契约只放在 Skill 与 `references/` 中按需加载。
4. **不做**：插件代码不自动执行测试/构建命令（是否执行由工作流按变更风险、项目要求与环境条件决定）；插件不创建线程/子进程/临时目录，不写项目文件，不读写数据库，不写 Hermes 全局配置，不访问网络。
5. **不是安全沙箱**：本插件只注入提示文字与 Skill，不提供操作系统级隔离、权限限制或命令执行控制；`project_roots` 的过宽目录保护只是误配置护栏，不是安全边界。「只读」角色契约是**提示词约束，不是工具级只读权限**：Hermes 默认后端没有 per-task `model`/`toolsets`，`file` 工具集同时包含读写，也没有 OS 级沙箱。v1.1.2 新增的 `delegation.worktree_isolation`（默认关闭、仅 git + 本地后端）可为每个子 Agent 提供独立 git worktree（工作区隔离，仍非工具级只读）。成本方面 v1.1.2 已移除 `delegation.max_cost_usd_per_call`，可用旋钮为 `delegation.max_iterations` / `oneshot_max_children` / `max_concurrent_children` / `child_timeout_seconds` / `max_summary_chars`，无美元硬上限与跨调用预算。

## 与 Hermes 原生能力配合

- Skill 会按条件引用 Hermes 现有技能：`systematic-debugging`（非平凡 Debug）、`requesting-code-review`（非平凡改动的提交前审查）、`test-driven-development`（测试驱动修复）、`codebase-inspection`（项目结构概览），以及原生 `/plan`、`todo_list`、`search_files`、`delegate_task` 等。
- 技能名称以**当前环境实际可用**为准：先看可用列表，按需加载一次；不可用或加载失败时回退到本 Skill 内置的简化步骤，**不会因此停止工作**，也不会声称使用了未加载的技能。不同 Hermes 环境的技能集合可能不同。
- 本插件**不修改** Hermes 全局配置或原生行为，不注册 hook，不自动执行测试/构建，不替用户开启 `verify_on_stop`。Hermes 原生 `agent.verify_on_stop`（默认 `false`）用于在编辑代码后缺少验证证据时提醒继续验证；可按需在 Hermes 配置中设为 `true`/`"auto"` 或设置环境变量 `HERMES_VERIFY_ON_STOP` 启用，代价是可能增加一次验证回合，由用户自行决定。

## 要求与兼容性

- **Hermes Agent ≥ 1.1.1**（`plugin.yaml` 声明 `requires_hermes: ">=1.1.1"`，实际验证版本 v1.1.1）。
- 本插件基于随 Hermes v1.1.1 提供的 `hermes_sdk`（当前 `0.1.0-beta`）。**SDK 仍为 beta**，Hermes 升级后其公开接口可能变化；升级 Hermes 后请重新核对/验证本插件，不要假定长期兼容。
- 本插件**没有额外 Python 依赖**。
- 安装需要 `git` 与访问 GitHub 的网络。

## 安装

```bash
hermes plugins install bobvane/hermes-code-agent/plugin --no-deps
hermes plugins enable hermes-code-agent
hermes plugins config hermes-code-agent
```

插件包位于仓库的 `plugin/` 子目录；安装器只获取该子目录（`plugin.yaml`、`__init__.py`、`skill/SKILL.md` 及 `skill/references/` 下的契约文件）。Skill 加载时 Hermes 会注入 `[Skill directory: <绝对路径>]`；角色契约以文件路径指针传给子 Agent，不内联大段文本。

## 配置

配置保存在 Hermes 配置的 `plugins.entries.hermes-code-agent.settings`（两个单段键）：

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `project_roots` | `list[str]` | `[]` | 具体项目目录的绝对路径列表；会话 cwd 等于或位于某项之下（含子目录）时启用提醒；空列表 = 不启用 |
| `workflow_enabled` | `bool` | `true` | 是否注入提醒（关闭后仍可手动用 `skill_view("hermes-code-agent:workflow")` 加载 Skill） |

示例：

```yaml
plugins:
  entries:
    hermes-code-agent:
      settings:
        project_roots:
          - /path/to/project
          - /another/project
        workflow_enabled: true
```

### 路径匹配规则

- `project_roots` 每一项必须是**存在的绝对路径目录**；相对路径、空字符串、不存在的目录、非字符串项会被忽略。
- 会话 `cwd` 必须是存在的绝对路径；`cwd` 等于某根目录或位于其下（含任意子目录）时启用提醒，否则不注入。
- 比较前会做 `expanduser` / `abspath` / `realpath` / `normcase` 归一：`..`、尾部斜杠、符号链接按真实路径处理；使用路径边界判断，**不是字符串前缀匹配**（例如 `/work/app` 不会匹配 `/work/application`）。
- **过宽目录保护**：`/`、顶层目录（如 `/data`、`/home`、`/tmp`）、`$HOME` 及其祖先会被忽略。请为每个配置项填写**一个具体项目目录**，不要把系统根目录、主目录或过宽的公共父目录写进去。
- `project_roots` 为空 → 不启用；`workflow_enabled` 仅布尔 `true` 启用，其他类型按未启用处理（不抛错、不影响会话）。
- 提醒在会话首次构建系统提示时渲染并按会话缓存（Hermes 原生行为）；提示被重建时才会重新判断，仅会话中改变 cwd 不保证触发重建。

## 首次启用与依赖准备

- `--no-deps` 只跳过**插件自身** Python 依赖的同意/安装，**不代表 Hermes 宿主不会进行依赖准备**。
- 全新的 `HERMES_HOME` 首次运行或首次 `enable` 时，Hermes 可能准备自身运行依赖、安装默认插件；这**可能需要网络且耗时较长**（测试环境观察：全新 HOME 首次依赖准备约 26 秒，首次 `enable` 约 30 秒；实际耗时取决于机器与网络）。
- 本插件本身没有额外 Python 依赖；上述是 Hermes 宿主行为，不是本插件启动的服务或额外依赖。

## 禁用与卸载

```bash
hermes plugins disable hermes-code-agent
hermes plugins remove hermes-code-agent
```

- `disable` 只把插件从启用列表移出，保留文件与配置。
- `remove` 删除插件目录、安装元数据条目以及该插件的配置条目；不会删除其他插件，也不改动插件目录以外的用户文件。
- **运行中卸载**：`remove` 只完成磁盘卸载（T0）；正在运行的 Gateway 进程中的旧模块/注册要等 Gateway 重新加载插件（例如重启 Gateway，或通过 Gateway 控制接口触发 `reload-plugins`）后才完全卸载（T1）。如果 Gateway 正在运行，请按 Hermes 的提示重启 Gateway 后再确认。
- Hermes 宿主管理的更新锁（`cache/plugin-update-locks/<id>.lock`）不由插件删除。
- 本插件无后台线程/子进程/临时目录，不写 `plugin-data`。

## 已验证范围与限制

- **v0.1.0**：已在隔离的 `HERMES_HOME` 中用 Hermes v1.1.1 实测本地子目录安装、启用、SDK 插件入口识别、Skill 注册与 `skill_view`、系统提示渲染与路径匹配、配置开关与异常配置处理、`disable`、`remove` 及清理；并从 GitHub 验证了子目录安装、启用、技能/提示加载与 `plugins update` 的「已是最新」检查路径。
- **v0.2.0**：本地单元测试与静态校验通过；已在隔离 `HERMES_HOME` 中完成本地子目录安装、启用、SDK 插件入口识别、Skill 注册/读取、提示渲染与路径边界、`plugins update`（已是最新路径）、`disable`、`remove` 及清理验证（阶段四）；已在生产环境以 pinned revision 部署并完成验收。
- **v0.3.7**：吸收 Anthropic Claude Code 团队代码评审实践（评审收敛、Finding 三分类与噪声治理、风险由变更决定与审批绑定具体提交、交付三问、事故回归检查集）；不采纳零人工合并/合并队列/feature flag/夜间自动修 PR。运行文件 13 个、301 字符提醒与激活逻辑不变。
- **v0.3.6**：吸收土豆姐 41 条提示词的工程纪律（目标复述与一次一问、间接证据黑名单与观测方法优先、两次修复失败怀疑共用前提、决策原则归因与 Agent 文本审计、可选 Skill 盲测）；不采纳 `/loop` 通宵自动合并、历史对话挖掘与外部连接器自动化。运行文件 13 个、301 字符提醒与激活逻辑不变。
- **v0.3.5**：吸收 X 帖「谷歌 18 个开源项目」的工程纪律（L2/L3 Spec 前置与约束一次定死、独立评审硬隔离、安全发现人工核验、大产物用引用与自愈错误）；不安装 18 个仓库中的运行时/产品绑定项目。运行文件 13 个、301 字符提醒与激活逻辑不变。
- **v0.3.4**：吸收 X 帖「通宵软件工厂」对应 7 个项目的工程纪律（验证 Proof bar、教训结构化优先、Explorer 角度与架构六镜头、按需 L3 主管契约）；不引入 Playwright/Bombadil 依赖、不启用无人自动合并。运行文件 13 个，激活逻辑与 301 字符提醒不变。
- **v0.3.3**：吸收 poteto/noodle 的评审契约与 Skill 纪律（意图/镜头/规模分级/Verdict/Lead Judgment、有序五步质量闸门、Skill 撰写自检、可选笔记耐久性、信任档位描述），并把 591 字符提醒收敛为 301 字符（渲染后）激活指针；激活逻辑、配置 schema 与 Skill 主流程不变。
- **v0.3.2**：吸收 cursor/plugins 的四项改进（可证伪验证协议、The Algorithm 与授权不跨轮继承、按需兼容性审计角色、发布质量闸门补 `__pycache__`/文件清单检查）；激活逻辑、配置 schema、提醒文本与 Skill 主流程不变。
- **v0.3.1**：适配 Hermes v1.1.2（移除已失效的 `delegation.max_cost_usd_per_call` 引用，补上真实成本旋钮、`checks` 回执与可选 `delegation.worktree_isolation` 的条件性说明）；激活逻辑、配置 schema、提醒文本与 Skill 主流程不变。
- **v0.3.0**：保留 v0.2.0 的激活与配置逻辑不变，新增 Skill 委派策略与角色契约文件；本地单元测试、真实 SDK 兼容检查与隔离 `HERMES_HOME` 生命周期验证通过（见 `docs/DESIGN-V0.3.0.md`）。普通对话不增加额外 token 成本；提醒文本仍为固定短段，未激活时返回空字符串。

**尚未验证**：完整交互会话中的委派收益与 token 成本、提示冻结/重建后的 Skill 契约实际表现、生产环境升级（本版本不自动升级已 pin 的生产实例）。`hermes_sdk` 仍为 `0.1.0-beta`，升级 Hermes 后需重新验证。`tests/` 属于仓库根的开发测试，不随公开插件包分发。

## 仓库内容

- `plugin/` — 可安装插件包：`plugin.yaml`、`__init__.py`、`skill/SKILL.md`、`skill/references/`
- `docs/DESIGN.md` — v0.2.0 基础设计说明
- `docs/DESIGN-V0.3.0.md` — v0.3.0 委派与角色契约设计说明
- `docs/DESIGN-V0.3.1.md` — v1.1.2 兼容性修订说明
- `docs/DESIGN-V0.3.2.md` — 验证协议与按需兼容性审计设计说明
- `docs/DESIGN-V0.3.3.md` — 评审契约与激活指针收敛设计说明
- `docs/DESIGN-V0.3.4.md` — 验证 Proof bar 与持续学习契约设计说明
- `docs/DESIGN-V0.3.5.md` — Spec 前置与评审硬隔离设计说明
- `docs/DESIGN-V0.3.6.md` — 目标对齐、观测纪律与前提审计设计说明
- `docs/DESIGN-V0.3.7.md` — 评审收敛与审批粒度设计说明
- `tests/` — 开发与兼容性单元测试（不随插件包分发）
- `LICENSE` — MIT

## 许可证

[MIT](LICENSE)
