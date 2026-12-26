# hermes-code-agent 设计说明

## 目标

为 Hermes Agent 的软件工程会话提供一套**轻量**工作流：

- 一个捆绑 Skill：规定「理解 → 计划 → 小步改 → 真实验证 → 如实汇报」的纪律；
- 一段按项目目录启用的系统提示提醒，让模型在配置的项目里记得加载并遵循该 Skill。

插件只使用 Hermes 官方插件与 Skill 机制，不改 Hermes 核心、不创建后台线程/子进程/临时目录、不写文件、不访问网络或数据库、不修改 Hermes 全局配置。

## 非目标

- 不实现测试执行器、自动修复循环、进程管理、状态机或项目数据库绑定；
- 不执行项目命令（测试/lint/构建由模型按 Skill 使用项目已有命令执行）；
- 不提供安全沙箱、权限隔离或命令执行控制；
- 不提供 CLI 子命令、斜杠命令或独立服务。

## 组件

| 组件 | 实现 |
|---|---|
| `plugin/plugin.yaml` | 插件清单：`name: hermes-code-agent`、`version: 0.1.0`、`requires_hermes: ">=1.1.1"`、两项配置的 `config_schema` |
| `plugin/__init__.py` | `hermes_sdk` 插件入口：`plugin = Plugin()`；`plugin.skill("workflow", "skill/SKILL.md")`；`plugin.system_prompt_section("hermes-code-agent.workflow", renderer, max_chars=1200)` |
| `plugin/skill/SKILL.md` | 工作流规则集（frontmatter `name: workflow` + 正文） |

使用的公开接口（Hermes v1.1.1 / `hermes_sdk` 0.1.0-beta）：

- `Plugin.skill(name, path, description="")`
- `Plugin.system_prompt_section(id, content, *, max_chars=None)`，renderer 为 `(session, services) -> str`，通过 `PromptSession.cwd` 获取会话目录，通过 `services.settings.get` 读取配置
- 无 legacy `register(ctx)`；无 `setup`/`on_cleanup`（插件无状态、无资源）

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
- 渲染结果：匹配且启用时返回一段固定短提醒（约 340 字符），否则返回空字符串。提醒由 Hermes 在会话首次构建系统提示时渲染并按会话缓存；会话中 cwd 变化或提示重建时才重新判断（Hermes 原生行为）。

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
- 未验证：长驻 Gateway 进程内运行时卸载（T1）、完整交互会话中的提示冻结/重建、GitHub `update`。
- 首次在全新 `HERMES_HOME` 运行/启用时，Hermes 宿主可能准备自身运行依赖并安装默认插件（需要网络，可能耗时）；`--no-deps` 只跳过插件自身依赖同意，不阻止宿主依赖准备；本插件自身无额外 Python 依赖。
