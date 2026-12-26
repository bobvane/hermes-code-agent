# 阶段四报告 —— 受控环境真实插件生命周期验证

- 日期：2026-12-25（CST）
- 授权：阶段四任务书（真实安装/启用/Skill 加载/提示注入/禁用/卸载；**不测 GitHub update**）。
- 环境边界：测试 `HERMES_HOME = <TEST_HOME>`（项目目录内，已清理）；**未使用生产 `<HERMES_HOME>` 作为 HERMES_HOME、未启动/停止任何 Gateway、未操作生产插件/配置、未访问生产密钥/数据库、未修改 宿主/Docker/systemd/网络、未使用 sudo、未推送 GitHub**。临时 HERMES_HOME 只是应用状态隔离，**不是 OS 沙箱**（Hermes 仍以 root 运行）。

## 1. Git 基线和本阶段提交

- 开始前：分支 `main`、HEAD `94a66c4`、工作区干净。
- 本阶段提交：`2fec231` `chore: 测试移出插件包到仓库根 tests/（安装包仅保留运行文件）`（`git mv plugin/tests → tests`；两测试文件 `ROOT = repo/plugin`；README/PLAN 同步）。
- 本报告随下一次本地提交入库；**未 push**；历史未改写。
- 测试结果（移动后）：系统 Python `Ran 24 tests OK (skipped=4)`；Hermes venv + `PYTHONPATH=<HERMES_REPO>` `Ran 24 tests OK`（0 skipped）。

## 2. 测试环境与 HERMES_HOME 实际路径

- `HERMES_HOME=<TEST_HOME>`
- `TMPDIR=<同上>/tmp`（项目目录内）
- 解释器/入口：`<HERMES_VENV>/bin/python <HERMES_REPO>/hermes <subcommand>`（用真实 `hermes` 启动脚本，使首次依赖准备后的自我重启能定位自身；见 §12 说明）
- 首次启动时 Hermes 在测试 HERMES_HOME 内准备自身运行依赖（经代理 `<PROXY>`，约 26 s，写入 `<TEST_HOME>/installs`、`cache/uv`，最终测试目录约 829 MB，全部在项目目录内，已清理）。
- 未创建/启动 Gateway；所有探测均为一次性 Python 进程（`discover_and_load` + 直接调用 Hermes 真实函数/工具）。

## 3. 安全边界核实结果

| 检查 | 结果 | 依据 |
|---|---|---|
| HERMES_HOME 解析 | 显式 `HERMES_HOME` 优先（override → 环境变量 → 平台默认） | `hermes_constants.py:250-257 get_hermes_home`；`get_process_hermes_home` 读 `HERMES_HOME` |
| 插件目录位置 | `get_hermes_home()/plugins` | `hermes_cli/plugins_cmd.py:314-316 _plugins_dir` |
| 是否会回退生产 `<HERMES_HOME>` | 不会：未设置时才会回退默认（并 warn）；本次显式设置且所有命令输出路径均为 test-home | 安装/启用/禁用/卸载输出与 `HERMES_HOME=` 探测 |
| 是否连接/控制生产 Gateway | 未启动/未连接；`disable` 仅提示 `No running gateway answered`（只查当前 HERMES_HOME 的 gateway） | disable 输出 |
| 是否读取生产密钥/DB | 未读取；所有配置/状态来自 test-home；未触碰 `<HERMES_HOME>/.env`、`projects.db` | 仅执行插件命令与 Hermes API |
| 生产环境基线复核（只读） | `<HERMES_HOME>/config.yaml` sha256 `<HASH>`、`.env` sha256 `<HASH>` 与 M0 基线一致；`<HERMES_HOME>/plugins` 仍为 `google hermes-mobile-app-connector qqbot weixin`；Gateway PID <PID> 存活 | sha256sum / ls / pgrep |
| 测试状态位置 | 全部位于 `<TEST_HOME>`（项目目录内）；探测脚本位于项目根，已删 | §11 |

## 4. 安装命令和实际结果

先做静态校验（项目内，`HERMES_HOME=test-home`，直接调用 CLI 同一实现函数）：
- `validate_plugin_dir(plugin/, require_sdk=False)` → **ok=True**，失败项 `[]`
- `validate_plugin_dir(plugin/, require_sdk=True)` → **ok=True**，失败项 `[]`
- `manifest_command(plugin/, check=True)` → **`plugin.yaml matches the SDK declarations`**

真实安装（**真实执行通过**）：
```
hermes plugins install file://<REPO>#plugin --no-deps
```
输出：`Cloning file://<REPO> (subdir: plugin)...`；`✓ Installed`；`Location: <TEST_HOME>/plugins/hermes-code-agent`；`Plugin installed but not enabled.`；`--no-deps: skipping dependency consent; the plugin stays disabled.`（exit 0，约 3.3 s）。
安装元数据（`<TEST_HOME>/plugins/.install-metadata.json`）：`{"hermes-code-agent": {"pinned": false, "revision": "<REVISION>", "source": "file://<REPO>#plugin"}}`——本地子目录 `file://…#plugin` 解析与记录正确。

## 5. 安装目录文件清单

安装后 `find <TEST_HOME>/plugins/hermes-code-agent`（**真实执行通过**）：
```
plugin.yaml
__init__.py
skill/SKILL.md
```
- **仅运行文件**：无 `docs/`、无 `tests/`、无 `README.md`、无历史报告、无 `.git`。
- 观察：安装刚完成时 `<TEST_HOME>/plugins/` 下有一个临时暂存目录 `.install-_qpzbhrm/plugin/.git/...`（clone 临时目录残留于插件目录旁）；后续 enable/remove 后复查已不存在。它不进入已安装插件目录，但若真实环境长期残留需留意（见 §12）。

## 6. SDK 加载和 Skill 注册结果（**真实执行通过**）

启用：`hermes plugins enable hermes-code-agent` → `Waiting for the default plugin install to finish…` → `✓ Plugin hermes-code-agent enabled.`（约 29.6 s；同时按 Hermes 默认行为在 test-home 安装默认插件 `google/hermes-mobile-app-connector/qqbot/weixin` 并做依赖同步——已知 F-08 行为）。

在 `HERMES_HOME=test-home` 的新进程中调用真实 `get_plugin_manager().discover_and_load(force=True)`：
- `mgr._plugins` 包含 `hermes-code-agent`；`LoadedPlugin`，`module = hermes_plugins.hermes_code_agent`；
- `isinstance(module.plugin, hermes_sdk.Plugin) == True`，`hasattr(module, "register") == False` → **SDK 插件入口被识别**；
- `module.plugin.surfaces = (SystemPromptSection(id='hermes-code-agent.workflow', content=<function _render_workflow_section>, max_chars=1200),)`；
- `mgr._plugin_skills = {'hermes-code-agent:workflow': Path('<TEST_HOME>/plugins/hermes-code-agent/skill/SKILL.md')}`；
- `mgr.find_plugin_skill('hermes-code-agent:workflow')` 返回该路径；`mgr.list_plugin_skills('hermes-code-agent') == ['workflow']`；metadata 含描述；
- `tools.skills_tool.skills_list()` 输出包含 `hermes-code-agent:workflow`（category `plugin`）；
- `tools.skills_tool.skill_view('hermes-code-agent:workflow')` 成功返回 JSON，`success: true`，content 长度 2779，含「Bundle context…」与完整 SKILL.md 正文。

## 7. 系统提示注入结果（**真实执行通过（API 级，无 Gateway 会话）**）

使用真实 `hermes_cli.plugins.render_system_prompt_sections(session_info, 128000)`（与系统提示构建同一渲染入口），`session_info` 按 `agent/system_prompt.py:93-106` 字段构造（含 `cwd`）。

| 配置（写入 test-home `config.yaml` 的 `plugins.entries.hermes-code-agent.settings`） | cwd | 结果 |
|---|---|---|
| 默认（无 settings） | repo、`test-home/proj/app` | `[]`（无 section） |
| `project_roots=[repo, test-home/proj/app]`, `workflow_enabled=true` | repo | section `hermes-code-agent.workflow`，len=341，含 `hermes-code-agent:workflow` |
| 同上 | `repo/plugin/skill`、`repo/`、`repo/plugin/..` | 命中（同上） |
| 同上 | `test-home/proj/app` | 命中 |
| `project_roots=[test-home/proj/app]` | `test-home/proj/app/sub`（新建目录） | 命中 |
| 同上 | `test-home/proj/application`（前缀相似兄弟目录） | `EMPTY`（不误匹配） |
| 同上 | `test-home/outside`、`repo` | `EMPTY` |
| 同上 | `test-home/proj/app/sub/../..`（规范化到 root 之外） | `EMPTY` |
| `workflow_enabled=false` | `test-home/proj/app` | `EMPTY` |
| `workflow_enabled="true"`（字符串，非法类型） | 同上 | `EMPTY`（fail-closed） |
| `project_roots="oops"`（非列表） | 同上 | `EMPTY` |
| `project_roots=["/", "/data", "/tmp", "~"]`（过宽） | `/data`、`/tmp`、repo | 全部 `EMPTY`（过宽根被忽略） |
| `project_roots=["", "relative/path", "<TEST_HOME>/missing", "<TEST_HOME>/proj/app"]` | `proj/app` / `outside` | 命中 / `EMPTY`（无效项忽略，有效根生效） |

说明：首轮负向测试把测试目录建在 repo（已配置根）内，因此按预期命中；改为独立根 `test-home/proj/app` 后重测得到上表结果（EMPTY 均符合预期）。section 文本 341 字符，开头 `## hermes-code-agent`，含 skill 名 `hermes-code-agent:workflow`。

## 8. 配置读取和路径匹配结果

- `services.settings.get` 从 `plugins.entries.hermes-code-agent.settings` 正确读到 `project_roots` 与 `workflow_enabled`（上表全部配置变体生效）；默认缺省时 `project_roots=[]` → 不注入；`workflow_enabled` 缺省=true。
- 绝对路径、`..`、尾斜杠、子目录、前缀相似目录（`app` vs `application`）、不存在/相对/空项、非列表类型、过宽根（`/`、`/data`、`/tmp`、`~`）全部与设计一致。

## 9. disable/remove 结果（**真实执行通过，T0**）

`hermes plugins disable hermes-code-agent` → `⊘ Plugin hermes-code-agent disabled.` + `No running gateway answered...`：
- 配置：`plugins.enabled` 中已无 `hermes-code-agent`；`plugins.disabled` 含 `hermes-code-agent`；`plugins.entries.hermes-code-agent` 保留（含 settings）。
- 文件：`plugins/hermes-code-agent/{plugin.yaml,__init__.py,skill/SKILL.md}` 仍存在。
- 新进程加载：`LoadedPlugin` 存在但 `enabled=False`、`error='disabled via config'`、`module=None`；`mgr._plugin_skills={}`；`find_plugin_skill=None`；`skills_list()` 不含 `hermes-code-agent:workflow`；`render_system_prompt_sections` 在配置根 cwd 下无本插件 section。

`hermes plugins remove hermes-code-agent` → `✗ Plugin hermes-code-agent removed from <TEST_HOME>/plugins`：
- 插件目录 `plugins/hermes-code-agent` 已删除；
- `.install-metadata.json` 中 `hermes-code-agent` 条目已清除（保留默认插件条目）；
- `config.yaml` 中已无 `hermes-code-agent`（enabled/disabled/entries 均无）；
- 其他默认插件目录（google 等）与 test-home 其他文件（`config.yaml`、`installs`、`skills`、`sessions`、`proj`、`outside` 等）保留；
- `find <TEST_HOME> -maxdepth 2 -name '*hermes-code-agent*'` 无结果。

## 10. T0/T1 未验证事项

- **T0（磁盘卸载）**：已验证（见 §9）。
- **T1（运行时卸载）**：**未执行**——本阶段未启动任何 Gateway，也没有生产 Gateway 操作；未验证「长驻进程内 reload/restart 触发 `on_unload` 后旧模块/注册是否完全消失」。已做的替代观察：disable/remove 后**新进程**重新加载时插件未激活（disabled 时 `module=None`）、skill 未注册、section 不输出；这只能证明「重启/新进程后的最终状态」，不能证明长驻进程内的 T1。源码结论（阶段 1.1/3.1）：disable/remove 不立即卸载已加载模块，需 reload/restart（T0/T1 两阶段）；本插件无 `on_unload`/线程/子进程，T1 只涉及注册项随管理器卸载。
- **未测**：GitHub update（按要求不做；当前提交未推送，且避免用远端旧版本）；`--ref` pinned 更新；Windows 行为。

## 11. 测试环境清理结果

清理前先列出准确目标（全部为本阶段创建）：
```
<TEST_HOME>/
.phase4-disabled.py  .phase4-probe.py  .phase4-render.py  .phase4-runner.py
.phase4-sdkcheck.py  .phase4-setcfg.py  .phase4-validate.py
```
执行（逐项精确路径，无通配符；未触碰其他文件）：
- `rm -rf <TEST_HOME>`
- 逐个 `rm -f` 上述 7 个探测脚本
- `rm -rf plugin/__pycache__ tests/__pycache__`（测试产生的缓存）
清理后：项目根仅 `.git`、`.gitignore`、`README.md`、`docs`、`plugin`、`tests`；`git status --porcelain` 为空（报告提交前）；`<HERMES_HOME>` 基线哈希/插件列表/Gateway <PID> 均未变化（§3）。

## 12. 尚未解决的问题 / 观察

1. **真实会话级验证未做**：section 渲染通过真实 `render_system_prompt_sections` 函数 + 构造的 session_info 验证，未在真实模型回合/Gateway 会话中验证 `PromptSession.cwd` 的实际来源与冻结/重建行为（本阶段按要求未启动 Gateway）。
2. **首次安装/启用的网络与副作用（F-08 已知）**：全新 HERMES_HOME 下，Hermes 自身运行依赖准备与 `enable` 时的默认插件安装会联网（本次经代理成功；测试目录 829 MB 多为 uv 缓存/运行环境）；`--no-deps` 只跳过插件自身依赖同意，不跳过 Hermes 自身同步（与阶段 3 报告一致）。
3. **临时 `.install-*` 暂存目录**：安装后曾观察到 `<TEST_HOME>/plugins/.install-_qpzbhrm/plugin/.git/...`，后续复查已消失；真实环境若异常中断可能残留，属于宿主安装清理行为，建议发布后留意（不在本插件代码控制内）。
4. **启动方式注意**：用自写 `runpy` runner 时，全新 HERMES_HOME 的依赖准备阶段会按 `argv[0]` 重启自身，导致 `FileNotFoundError: .../hermes`；改用真实启动脚本 `<HERMES_REPO>/hermes` 后正常。属测试脚本问题，不是插件缺陷。
5. **更新**：未测（按指令）；安装记录已保存 `source=file:///…/hermes-code-agent#plugin`、`pinned=false`、`revision=2fec231…`，正式发布后需用已推送仓库版本验证 `update`（re-clone 路径）。
6. **插件包结构**：本阶段已将 `tests/` 移出 `plugin/`；安装目录确认仅含 `plugin.yaml`、`__init__.py`、`skill/SKILL.md`。
7. 结论：**真实执行通过**——安装、启用、SDK 入口识别、Skill 注册与加载、系统提示注入（API 级）、配置读取、路径匹配、disable、remove、清理；T1 长驻进程与真实会话端到端留待后续（发布/真实验收时）。未发现需要修改插件代码的缺陷。
