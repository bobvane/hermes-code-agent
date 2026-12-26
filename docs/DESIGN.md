# hermes-code-agent 设计说明

## 目标

为 Hermes Agent 的软件工程会话提供一套**轻量**工作流：

- 一个捆绑 Skill：规定「理解项目 → 计划与范围 → 影响面与小步修改 → 真实验证与回归 → 根因 Debug → 独立视角 Review 与如实汇报」的决策规则，并按风险分级（L0–L3）控制流程开销（v0.2.0）；
- 一段按项目目录启用的系统提示提醒（4 条行动，约 437 字符），让模型在配置的项目里保持工程纪律；不重复 Skill 细节，不产生额外模型调用。

插件只使用 Hermes 官方插件与 Skill 机制，不改 Hermes 核心、不创建后台线程/子进程/临时目录、不写文件、不访问网络或数据库、不修改 Hermes 全局配置。

## 非目标

- 不实现测试执行器、自动修复循环、进程管理、状态机或项目数据库绑定；
- 不执行项目命令（测试/lint/构建由模型按 Skill 使用项目已有命令执行）；
- 不提供安全沙箱、权限隔离或命令执行控制；
- 不提供 CLI 子命令、斜杠命令或独立服务。

## 组件

| 组件 | 实现 |
|---|---|
| `plugin/plugin.yaml` | 插件清单：`name: hermes-code-agent`、`version: 0.2.0`、`requires_hermes: ">=1.1.1"`、两项配置的 `config_schema` |
| `plugin/__init__.py` | `hermes_sdk` 插件入口：`plugin = Plugin()`；`plugin.skill("workflow", "skill/SKILL.md")`；`plugin.system_prompt_section("hermes-code-agent.workflow", renderer, max_chars=1200)` |
| `plugin/skill/SKILL.md` | 工作流规则集（frontmatter `name: workflow` + 正文） |

使用的公开接口（Hermes v1.1.1 / `hermes_sdk` 0.1.0-beta）：

- `Plugin.skill(name, path, description="")`
- `Plugin.system_prompt_section(id, content, *, max_chars=None)`，renderer 为 `(session, services) -> str`，通过 `PromptSession.cwd` 获取会话目录，通过 `services.settings.get` 读取配置
- 无 legacy `register(ctx)`；无 `setup`/`on_cleanup`（插件无状态、无资源）

## 工作流与原生能力路由（v0.2.0）

Skill 分为六部分，每部分有明确的执行/跳过条件；细节见 `plugin/skill/SKILL.md`：

1. **Project Recon**：按任务逐步扩展读取——从直接相关的文件/配置开始，需要时再读 `AGENTS.md`/README、构建与测试配置、相关模块、调用方、现有测试，不默认扫描整个仓库；确认验证命令。
2. **Plan & Scope**：编辑前说明改动、边界与验证方式；非平凡任务用 `/plan` 或 `todo_list`。
3. **Impact & Small Changes**：用 `search_files`/`git grep` 查调用方、配置、资源、测试、CI、文档；保持最小 diff。
4. **Verification & Regression**：可行时记录基线；先做最小相关验证，再按变更风险、影响面、项目要求与环境条件逐步扩大（全量/构建/lint 非默认义务）；UI/设备任务要求可用的构建与模拟器/真机/产物证据；禁止跳过检查；明确区分未执行、部分、全量与环境受限，不把静态检查说成运行时验证。
5. **Debug & Root Cause**：先复现并缩小范围，给出根因证据，做最小修复，再复跑失败用例与相关测试。
6. **Review & Report**：检查完整 `git diff` 与影响清单，以反例/边界/遗漏视角审查；L1 仅自查 diff；L2/L3 根据风险/跨文件影响/回归风险判断是否需要独立审查，需要且可用时才用 `requesting-code-review`/独立 reviewer（`delegate_task`），不可用时明确说明并做加强版自查，不把自查冒充独立审查；最后报告证据、风险与未验证项。

- **复杂度分级**：L0 只读/问答/纯文档不增加流程；L1 小改动只做快速侦察、相关检查与 diff 自查；L2 非平凡改动走完整流程；L3 大型/高风险先用 `/plan` 拆解并继承完整工作流；同时符合 L2/L3 时按 L3 处理。
- **安全边界优先**：用户指令/项目习惯可覆盖普通流程步骤与风格偏好，但不能覆盖明确的安全、隐私、权限或授权限制（不读密钥、不绕过失败检查、不越出授权范围）。
- **原生技能路由与回退**：按条件引用当前环境实际可用的 `systematic-debugging`、`requesting-code-review`、`test-driven-development`、`codebase-inspection`（及原生 `/plan`、`todo_list`、`search_files`、`delegate_task`）；加载前确认可用、按需加载一次；不可用或加载失败时使用本 Skill 内置步骤继续，不阻塞、不虚构调用结果。
- **不修改原生配置**：不改 `agent.verify_on_stop`、`checkpoints` 等用户设置；README 仅说明 `verify_on_stop` 默认关闭、可选启用方式与可能的额外验证回合成本，由用户自行决定。
- **可选笔记**：`.hermes/code-agent/` 保留为可选项目笔记机制；插件不创建、修改或删除这些文件。
- 插件代码仍只注册 Skill 与 section；v0.2.0 的插件代码变更仅限于提醒文本常量与版本号，不新增配置、Hook、线程、子进程、网络或依赖。

## 配置

`plugins.entries.hermes-code-agent.settings`，两个单段键：

| 键 | 类型 | 默认 | 行为 |
|---|---|---|---|
| `project_roots` | `list[str]` | `[]` | 项目根目录绝对路径列表 |
| `workflow_enabled` | `bool` | `true` | 仅布尔 `true` 启用提醒；其他值按未启用处理 |

配置只读，插件不写配置、不写 `plugin-data`。读取异常或配置类型非法时不抛错，按不启用处理。

## 路径匹配

- 根目录条目：必须为非空字符串、绝对路径、经 `expanduser`/`abspath`/`realpath`/`normcase` 后存在且为目录；无效条目忽略。
- 会话 cwd：必须为非空绝对路径且存在；否则不匹配。
- 归属判断：`os.path.commonpath((cwd, root)) == root`，基于真实路径，避免字符串前缀误匹配（如 `/work/app` 与 `/work/application`）；`..`、尾斜杠与符号链接按真实路径归一。
- 过宽目录保护：文件系统根、顶层目录（如 `/data`、`/home`、`/tmp`）、`$HOME` 及其祖先被忽略。该保护只是误配置护栏，**不是安全边界**；应只配置具体项目目录。
- 渲染结果：匹配且启用时返回一段固定短提醒（4 条，正文约 437 字符），否则返回空字符串。提醒由 Hermes 在会话首次构建系统提示时渲染并按会话缓存；提示重建时才重新判断（仅 cwd 变化不保证触发重建，Hermes 原生行为）。

## 安装与生命周期

- 插件包位于仓库 `plugin/` 子目录；Hermes v1.1.1 支持 Git 子目录安装：
  `hermes plugins install bobvane/hermes-code-agent/plugin --no-deps`
- 安装器只检出并发布 `plugin/` 子目录（`plugin.yaml`、`__init__.py`、`skill/SKILL.md`）。
- `enable`/`disable` 通过 Hermes 的启用列表控制插件是否加载；`remove` 删除插件目录、安装元数据条目与该插件配置条目。
- 卸载分两阶段：`remove` 完成磁盘卸载（T0）；运行中 Gateway 进程内的旧模块/注册需 Gateway 重新加载插件（重启或 `reload-plugins` 控制请求）后才完全卸载（T1）。
- 插件不创建线程/子进程/临时目录，不写 `plugin-data`；宿主更新锁由 Hermes 管理。

## 兼容性与已知限制

- 基线：Hermes v1.1.1；`hermes_sdk` 当前为 `0.1.0-beta`，接口可能随 Hermes 升级变化，升级后需重新验证。
- 已在隔离 `HERMES_HOME` 中实测：本地子目录安装、启用、SDK 入口识别、Skill 注册与加载、系统提示渲染与路径匹配、配置开关与异常配置、`disable`、`remove`、清理。
- 未验证：远端有新提交时的实际升级路径、长驻 Gateway 进程内运行时卸载（T1）、完整交互会话中的提示冻结/重建。v0.2.0 已完成本地测试与静态校验，并在隔离 `HERMES_HOME` 完成本地安装、启用、Skill/提示渲染、`disable`、`remove` 生命周期验证；尚未发布，GitHub 安装/升级验证留待发布后阶段。
- 首次在全新 `HERMES_HOME` 运行/启用时，Hermes 宿主可能准备自身运行依赖并安装默认插件（需要网络，可能耗时）；`--no-deps` 只跳过插件自身依赖同意，不阻止宿主依赖准备；本插件自身无额外 Python 依赖。
