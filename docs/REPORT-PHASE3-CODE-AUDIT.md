# 阶段三报告 —— 代码审计与静态验证

- 日期：2026-12-25（CST）
- 授权：阶段三任务书。只操作项目目录内文件；**未执行 install/enable/disable/remove、未启动/停止 Gateway、未改 Hermes 安装/配置、未访问生产密钥/DB、未推送 GitHub、未创建 VM/容器/用户**。
- 开始前核对：分支 `main`、HEAD `697d143`、工作区干净、阶段二文件（`plugin.yaml`、`__init__.py`、`skill/SKILL.md`、`tests/*`、`docs/REPORT-PHASE2-IMPLEMENTATION.md`）齐全——与任务书一致。
- 说明：本文引用的 `plugin/tests/` 与 `tests/` 路径属于历史测试记录；当前公开发布包不包含 `tests/` 目录。

## 1. Git 基线和工作区状态

- 分支 `main`；HEAD `697d143`（`feat: 阶段二最小 hermes_sdk 插件`）；未推送提交：`3521711`、`8d0f73a`、`f5658b5`、`697d143`（均保留，未改写/未 push）。
- 阶段三改动前工作区干净；本阶段修改见 §7（本地新提交，未 push）。

## 2. 逐文件审计结果

| 文件 | 审计结论 |
|---|---|
| `plugin.yaml`（由根目录移入 `plugin/`，内容未变） | 仅 5 个字段：`name`/`version`/`description`（含冒号已加引号）/`requires_hermes: ">=1.1.1"`/`config_schema`（`project_roots: list` 默认 `[]`、`workflow_enabled: bool` 默认 `true`，单段键，带 description）。未添加未核实字段（`manifest_version`/`api_version` 等省略）；无 `python_dependencies`/`requires_env`/`provides_*`。`requires_hermes` 通过官方 spec 校验（见 §5）。 |
| `plugin/__init__.py`（~115 行） | 仅 `from hermes_sdk import Plugin` + `import os`（stdlib）；`plugin = Plugin()`（无 legacy `register`）；两处声明：`plugin.skill("workflow", "skill/SKILL.md")`、`plugin.system_prompt_section("hermes-code-agent.workflow", _render_workflow_section, max_chars=1200)`。导入时无文件写入/网络/子进程/线程（只有声明与函数定义）。无 `plugin.setup`/`on_cleanup`（无资源）。异常处理：`_read_setting` 与 renderer 最外层 `except Exception` 返回默认/空串（见 §4 讨论）。无多余抽象：5 个小函数各有单一职责，无重复代码。 |
| `plugin/skill/SKILL.md`（32 行） | frontmatter `name: workflow` + `description`；正文 6 步（理解/计划/小步改/用项目已有命令验证/修真实失败/如实汇报）+ 可选 `.hermes/code-agent/` 笔记 + 边界。简洁可执行；未复述 Hermes 原生 `/plan`、verify、auto-lint、checkpoints 的具体用法，只引用「项目已有命令」。 |
| `plugin/tests/test_plugin.py` | stub `hermes_sdk`（保存并恢复 `sys.modules`）；声明检查 + 渲染/路径/配置/过宽目录/异常兜底用例；临时目录建在 `plugin/tests/` 下并清理；无网络/子进程/生产路径。 |
| `plugin/tests/test_sdk_compat.py` | 真实 `hermes_sdk` 存在时运行（否则 skip）：`plugin` 为 `hermes_sdk.Plugin`、无 legacy `register`、`Skill.resolve` 在包内、`SystemPromptSection` id/max_chars、`PromptSession.cwd` 存在、renderer 空匹配返回 `""`。不导入 Hermes 运行时代码、不读配置/DB。 |
| `README.md` | 已更新：状态、`project_roots` 填写建议（具体项目目录，不填 `/`、`/data` 等）、安装命令改为 `bobvane/hermes-code-agent/plugin`（插件包在 `plugin/` 子目录）、文件说明、已知边界（T0/T1、宿主锁、`--no-deps`、首次 enable 联网）——与代码行为一致。 |

## 3. SDK API 使用正确性

- 入口：模块级 `plugin = Plugin()`，无 `register`（`hermes_cli/plugin_sdk/runtime.py:25-34 _declaration` 才会按 SDK 插件识别；已由真实 SDK 测试确认 `isinstance(plugin, hermes_sdk.Plugin)` 且模块无 `register`）。
- Skill：`Plugin.skill(name, path, description="")`（`hermes_sdk/plugin.py:385-390`），`path` 为包内相对文件；真实 SDK 下 `Skill.resolve(plugin_dir)` 解析到 `plugin/skill/SKILL.md` 成功。
- System prompt section：`Plugin.system_prompt_section(id, content, *, max_chars=None)`（`plugin.py:529-544`）；renderer 为 2 个必需位置参数 `(session, services)`——符合 `hermes_cli/plugin_sdk/surface.py:_renderer` 规则（第二必需位置参数时注入 `services`），因此 renderer 内可用 `services.settings.get`。
- 配置：`services.settings.get(key, default)`（`hermes_sdk/services.py:301-322`）只读；未调用 `set`。
- cwd：renderer 使用 `session.cwd`（`PromptSession.cwd`，`hermes_sdk/surface.py:58-69`），未调用 `ctx.session_cwd()`。
- 未使用任何 Hermes 内部模块 import；仅 `hermes_sdk` + stdlib `os`。
- 官方校验：`validate_plugin_dir(..., require_sdk=True)` 输出 `PASS | Python SDK | Public declarations match the manifest`；`manifest_command(check=True)` 输出 `plugin.yaml matches the SDK declarations`。

## 4. 路径安全审查结果

- **要求绝对路径**：`_real_dir` 对非字符串/空串/相对路径（`os.path.isabs` 为假）返回 `None` → 忽略；cwd 同样要求绝对且 `isdir`。
- **规范化**：`expanduser` → `abspath` → `realpath` → `normcase`；`..`、尾部斜杠、符号链接全部归一（测试覆盖 `sub/../..`、`sub/`、symlink cwd）。
- **前缀误匹配**：用 `os.path.commonpath((cwd, root)) == root`，不是字符串前缀；`/work/app` 不匹配 `/work/application`（测试 `test_prefix_sibling_is_not_a_match`）。Windows 跨盘 `ValueError` 视为不匹配。
- **无效路径**：不存在目录、非字符串、空串、相对路径均忽略；`project_roots` 非 list → 视为空；`settings.get` 抛异常 → 返回空（不抛错）。
- **过宽目录保护（本阶段新增，最小措施）**：`_is_too_broad(path)` 拒绝——文件系统根（`/`）、顶层目录（`/data`、`<HOME_ROOT>`、`/tmp` 等，`dirname(dirname(p)) == dirname(p)`）、`$HOME` 及其祖先。被拒项静默忽略（与无效项一致）；与有效根同列时不影响有效根。README 明确：`project_roots` 应填**具体项目目录**，不要填系统/公共父目录。**局限（如实说明）**：这不是安全边界，也不能识别所有过宽目录（如 `<HERMES_HOME>/workspace` 这类多仓库父目录仍会被接受，只能靠配置文档约束）；未引入白名单/权限系统。
- **异常静默问题（审计讨论）**：renderer 最外层 `except Exception: return ""` 与 `_read_setting` 的兜底会掩盖配置读取异常（表现为不提醒而非报错）。这是按 SDK section「fail-open/不抛错」语义做的取舍；未加日志（避免引入 logging 依赖与噪声）。风险：配置写错时用户看不到提醒但无报错——由 README 配置说明与测试覆盖缓解；如需可观测性，可在后续版本用 `logging` 记录 warning（一行改动）。

## 5. Manifest 静态验证结果

**（A）本阶段发现并修复的阻塞问题：插件安全扫描 dangerous → 无法安装**

- 修复前对仓库根（当时即插件目录）运行 Hermes 的 `plugins_install_scan.scan_plugin`：**verdict = dangerous，75 findings**（4 critical `agent_config_mod_shell`、3 high（`setuid_setgid`/`nopasswd_sudo`）、若干 medium/low），来源全部是仓库内历史文档/报告（历史设计稿与早期核实报告等）。`should_allow_plugin_install` 对 dangerous 返回 **False（Blocked，--force 也不能覆盖）** → 若按原结构安装会被 Hermes 直接拒绝。
- 根因：Hermes 插件扫描遍历**整个插件目录**（`plugins_install_scan._walk`，仅排除 `.git/__pycache__/node_modules/venv/...`，不排除 `docs/` 或 `.md`）；旧计划与早期报告中包含 shell 命令片段、权限/路径示例等文字，被规则命中。
- **最小修复**：把可安装插件包移入 `plugin/` 子目录（`plugin.yaml`、`__init__.py`、`skill/`、`tests/`；`git mv`，历史保留），`docs/`、`README.md`、`.gitignore` 留在仓库根，**不删除、不改写任何历史报告内容**；README/PLAN 的安装命令与目录布局同步为 `bobvane/hermes-code-agent/plugin`。附带好处：宿主安全盘点等文档不进入插件包。
- 修复后：`scan_plugin(plugin/)` → **verdict = safe，2 findings（均为 low `agent_config_ref`，来自 SKILL.md 提及 `AGENTS.md` 作为项目约定文件，非危险）**；`should_allow_plugin_install` → `(True, 'Allowed (clean scan)')`。

**（B）官方校验函数结果**（直接调用 Hermes 源码中 CLI 所用的同一函数；见下「执行方式说明」）

| 校验 | 结果 |
|---|---|
| `validate_plugin_dir(plugin/, require_sdk=False)` | **ok=True**；逐项 PASS：manifest 解析、manifest fields（name/version/description）、requires_hermes `>=1.1.1` parses、config schema shape valid、requires_env、oauth、loadable（`__init__.py`）、python dependencies（none）、capability probe（register() ran in isolation）、declared tools/hooks/middleware matches、built-in tool collisions、security scan（safe）、no core override |
| `validate_plugin_dir(plugin/, require_sdk=True)` | **ok=True**；同上 + `PASS | Python SDK | Public declarations match the manifest` |
| `plugins manifest <plugin/> --check`（`manifest_command(Path, check=True)`） | **通过**：`plugin.yaml matches the SDK declarations`（不写文件；check=True 只比对） |

**执行方式说明（未执行 `hermes plugins validate` CLI 的原因）**：先确认了源码中 `validate`/`manifest --check` 只读、无生产副作用（`plugins_cmd_catalog.cmd_validate` → `plugin_validate.validate_plugin_dir`；`plugin_sdk/manifest.py:76-105 manifest_command(check=True)` 不写 manifest；capability probe 用临时 scratch 作 `HERMES_HOME` 且 `-B -P` 子进程，不读生产配置）。实际尝试 CLI 时：由于我们一开始把临时 `HERMES_HOME`/`TMPDIR` 建在项目根内（`.tmp/`），validate 的安全扫描遍历到该临时树而超时；已清理该目录并改为在 `/tmp` 下用一次性空 `HERMES_HOME` 调用**同一校验函数**（脚本已删，无残留）。未使用真实 `<HERMES_HOME>` 作为 HERMES_HOME。**未执行** install/enable/disable/remove。

## 6. 测试结果（修复后）

| 运行方式 | 结果 |
|---|---|
| 系统 Python：`cd plugin && /usr/bin/python3 -m unittest discover -s tests` | **Ran 24 tests — OK (skipped=4)**（4 个真实 SDK 兼容测试因系统 python 无 pydantic 跳过；其余 20 通过） |
| Hermes venv Python + `PYTHONPATH=<HERMES_REPO>`：同命令 | **Ran 24 tests — OK（0 skipped）**（含 4 个真实 SDK 兼容测试） |

- 与阶段二对比：22 → **24** tests（新增 `test_too_broad_roots_are_ignored`、`test_broad_root_detection`，覆盖过宽目录保护）；无删除/放宽既有断言。
- 覆盖空白（如实）：真实 Hermes 会话中 `PromptSession.cwd` 的实际取值、section 渲染与冻结/重建、`services.settings.get` 读真实配置、skill 列表与 `skill_view` 加载、真实 install/enable/disable/remove —— 均**未测**（留阶段 4）。

## 7. 发现的问题及修复内容

| # | 问题 | 严重度 | 修复 |
|---|---|---|---|
| P3-1 | 插件目录含 `docs/` 历史报告 → 安全扫描 `dangerous`（75 findings，含 critical），安装会被 Hermes 阻止（`--force` 无法覆盖） | **阻塞** | 插件包移入 `plugin/` 子目录（`git mv`）；docs 留仓库根；README/PLAN 安装与布局说明同步。修复后扫描 `safe`、`allowed (clean scan)` |
| P3-2 | `project_roots` 接受 `/`、`/data`、`~` 等过宽目录 → 提醒会在大量无关会话出现 | 中 | 新增 `_is_too_broad`（拒绝根目录/顶层目录/`$HOME` 及祖先）+ 2 个测试 + README 明确填写要求；不改动其他行为 |
| P3-3 | `README`/`PLAN` 安装命令与目录布局因 P3-1 过期 | 低 | 同步为 `plugin/` 子目录布局与 `bobvane/hermes-code-agent/plugin` 安装命令 |

未发现 SDK 用法错误、导入副作用、文件写入/网络/子进程/线程、不必要的抽象或重复代码。Skill 与 README 未发现与代码行为不一致处。

## 8. 尚未验证的风险

1. **真实安装路径**：`hermes plugins install bobvane/hermes-code-agent/plugin --no-deps`（GitHub 子目录简写）及本地 `file://` 子目录安装是否可用，需阶段 4 实测；当前仅静态验证通过。
2. 真实会话中的 `PromptSession.cwd`（从项目目录/子目录启动、会话切换 cwd、prompt 重建后重新判定）未实测；section 每会话冻结一次属宿主行为（阶段 1.1 源码结论）。
3. SDK 仍为 `0.1.0-beta`；升级 Hermes 后需重跑 `test_sdk_compat.py` 并复核 `Plugin`/`PromptSession`/`services.settings` 接口。
4. 扫描结果中仍有 2 条 low `agent_config_ref`（SKILL.md 提到 `AGENTS.md`）；不影响 verdict（safe），若未来扫描规则收紧需复查。
5. `_is_too_broad` 不能识别所有过宽父目录（如 `<HERMES_HOME>/workspace`），只靠 README 约束。
6. `hermes plugins validate`/`manifest --check` 是通过直接调用同一实现函数完成的（因 CLI 启动在临时 HERMES_HOME 下触发依赖同步/扫描临时树超时）；阶段 4 可在真实环境/干净环境重跑 CLI 形式确认。

## 9. 是否具备进入真实安装验证阶段的条件

- **代码与静态校验层面：具备**——24 项本地测试通过（含真实 SDK 声明兼容），`validate_plugin_dir`（普通与 `--require-sdk`）全部 PASS，`manifest --check` 通过，安全扫描 `safe`（clean scan allowed），无 install/enable 之外的未决静态问题。
- **需总指挥确认一项结构变更**：为绕开安全扫描阻塞，插件包已从仓库根移至 `plugin/` 子目录（安装标识变为 `bobvane/hermes-code-agent/plugin`）；README/PLAN 已同步，历史文档未删改。若不同意该结构，可回退本提交并改用其他方案（如把文档移出插件包的其他布局）。
- 真实生命周期验证（阶段 4）仍需单独审批，且建议在受控范围内进行：优先临时 HERMES_HOME/Profile（非生产 Gateway），先 `validate` CLI → `install --no-deps` → `enable` → `list/skills_list/skill_view` → 会话 prompt 渲染 → `disable`/`remove`；不直接在生产 Gateway 上做未经验证的实验。

## 10. 本阶段 Git 变更（相对 `697d143`）

- 重命名（`git mv`，内容除 `__init__.py`/`tests` 外未变）：`plugin.yaml → plugin/plugin.yaml`、`__init__.py → plugin/__init__.py`、`skill/SKILL.md → plugin/skill/SKILL.md`、`tests/test_plugin.py → plugin/tests/test_plugin.py`、`tests/test_sdk_compat.py → plugin/tests/test_sdk_compat.py`。
- 修改：`plugin/__init__.py`（新增 `_is_too_broad` + 在 `_normalized_roots` 中应用）、`plugin/tests/test_plugin.py`（+2 测试）、`README.md`、`docs/PLAN.md`（`plugin/` 布局与安装命令、P3-1 说明）。
- 新增：`docs/REPORT-PHASE3-CODE-AUDIT.md`（本报告）。
- 未删除任何文件/提交；未 push。本地提交 SHA 见提交后回报。
