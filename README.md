# hermes-code-agent

给 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 的**轻量软件工程工作流插件**：一个捆绑 Skill + 一段按项目目录启用的系统提示提醒。只用 Hermes 官方插件/Skill 机制，不改 Hermes 核心、不启动后台服务、不执行命令、不访问网络或数据库。

- 插件版本：`0.1.0`
- 要求 Hermes：`>= 1.1.1`（在 Hermes v1.1.1 上验证）
- 许可证：[MIT](LICENSE)

## 功能

1. **捆绑 Skill**（`hermes-code-agent:workflow`）：理解任务 → 先计划 → 小步修改 → 用项目已有命令真实验证（未验证就如实说明）→ 汇报结果；失败时分析原因并修复。
2. **按项目启用的提醒**：当会话工作目录位于 `project_roots` 中某个项目根目录（含其子目录）内时，在系统提示中加入一小段工作流纪律；其他目录不注入。
3. **不做**：不自动执行测试/构建命令，不创建线程/子进程/临时目录，不写项目文件，不读写数据库，不写 Hermes 全局配置，不访问网络。
4. **不是安全沙箱**：本插件只注入提示文字与 Skill，不提供操作系统级隔离、权限限制或命令执行控制；`project_roots` 的过宽目录保护只是误配置护栏，不是安全边界。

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

插件包位于仓库的 `plugin/` 子目录；安装器只获取该子目录（`plugin.yaml`、`__init__.py`、`skill/SKILL.md`）。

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
- 提醒在会话首次构建系统提示时渲染并按会话缓存（Hermes 原生行为）；会话中改变 cwd 或提示被重建时才会重新判断。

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

已在隔离的 `HERMES_HOME` 中用 Hermes v1.1.1 实测：本地子目录安装、启用、SDK 插件入口识别、Skill 注册与 `skill_view`、系统提示渲染与路径匹配、配置开关与异常配置处理、`disable`、`remove` 及清理。

**尚未验证**：长驻 Gateway 进程内的运行时卸载（T1）、完整交互会话中的提示冻结/重建、GitHub `update`（发布后验证）。此外 `hermes_sdk` 仍为 `0.1.0-beta`，升级 Hermes 后需重新验证。

## 仓库内容

- `plugin/` — 可安装插件包：`plugin.yaml`、`__init__.py`、`skill/SKILL.md`
- `docs/DESIGN.md` — 公开设计说明
- `LICENSE` — MIT

## 许可证

[MIT](LICENSE)
