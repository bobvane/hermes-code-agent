# 阶段 3.1 报告 —— Hermes v1.1.1 子目录安装机制只读核实

- 日期：2026-12-25（CST）
- 范围：**只读**检查本机 `<HERMES_REPO>`（v1.1.1，`4f19896848cf`）源码；**未安装/启用/禁用/卸载插件、未运行 install/update/remove、未修改任何代码或配置、未创建临时 HERMES_HOME、未触碰 Gateway**。唯一写入为本报告文件。
- Git 基线：分支 `main`、HEAD `dcc0d2e`、工作区干净；未推送提交 5 个：`3521711`、`8d0f73a`、`f5658b5`、`697d143`、`dcc0d2e`（均保留）。
- 说明：本文引用的 `plugin/tests/` 路径属于历史测试记录；当前公开发布包不包含 `tests/` 目录。

## 1. 结论摘要

1. **支持子目录安装**：v1.1.1 的 `_resolve_git_url` 原生解析 `owner/repo/subdir` 与 `<git-url>#subdir` 两种形式。
2. **正确安装命令**：`hermes plugins install bobvane/hermes-code-agent/plugin --no-deps`（等价：`hermes plugins install https://github.com/bobvane/hermes-code-agent.git#plugin --no-deps`）。
3. **安装包边界**：只发布 `plugin/` 子目录树（`plugin.yaml`、`__init__.py`、`skill/SKILL.md`，以及当前放在该子目录内的 `tests/`）；仓库根 `docs/`、`README.md`、`.gitignore`、开发计划与历史报告**不会**进入安装目录。
4. **更新**：子目录安装不带 `.git`，`hermes plugins update hermes-code-agent` 走「按记录的 `source`（`url#subdir`）重新 clone 并原子替换目录」路径，**支持 update**；也可重新 `install` 覆盖。
5. **卸载**：`disable` 仅改启用列表、保留文件；`remove` 只删该插件自己的安装目录与配置/元数据条目，不删除插件目录外的文件；运行中的 profile 会拒绝 remove（除非 `--force`，且 `--force` 会留 marker，见 REPORT-05）。
6. **具备进入真实安装测试的条件**；唯一需注意：当前 `plugin/tests/` 会被一起安装进插件目录（见 §4 边界说明）。

## 2. 安装标识解析（`hermes_cli/plugins_cmd.py:319-430 _resolve_git_url`）

- 入口 `cmd_install`（`plugins_cmd_install.py:381`）调用 `_resolve_git_url(identifier)`。
- 解析逻辑（源码实读）：
  - `owner/repo` → `https://github.com/owner/repo.git`（无 subdir）。
  - `owner/repo/subdir...`：`parts = identifier.split("/")`，`len >= 2`；`len >= 3` 且 `parts[2]` 不是 `tree`/`blob`/`raw` 等浏览器段时：`subdir = "/".join(parts[2:])`，`url = https://github.com/{parts[0]}/{parts[1]}.git`。
  - `https://github.com/owner/repo/tree/<ref>/<subdir>`（浏览器 URL）：`parts[2] == "tree"` → `subdir = "/".join(parts[4:])`（忽略 ref 段；`blob` 则 subdir 从 `parts[3:]` 并保留文件名）。
  - `<git-url>#<subdir>`：任何带 scheme 的 URL 按 `#` 切分，`subdir = fragment`（需先命中前面 URL 分支且未被上述规则改写）。
  - `https://github.com/owner/repo.git#subdir`：`parts` 长度为 2（`owner`, `repo.git#subdir`）→ 不满足 `len >= 3` → 走 `#` 分支：`git_url = https://github.com/owner/repo.git`，`frag = subdir`。
  - 非 URL 且含 `#` 的 `owner/repo#subdir` 也支持（`partition("#")` 后按 `owner/repo` 解析）。
  - `_resolve_subdir_within(tmp_clone, subdir)`（`plugins_cmd_git.py:158-191`）：拒绝绝对路径、空段、`.`/`..`、反斜杠、`~`、`.git` 目录段，解析后必须仍在 clone 根内（`relative_to`），且必须是目录，否则报 `PluginOperationError`。
  - 裸 `https://github.com/owner/repo/subdir`（无 `.git`、无 `#`、无 `/tree/`）不会被识别为 subdir，会按普通 URL clone（GitHub 上不可 clone）——**不要用这种写法**。

## 3. 两种安装地址核实结果

| 形式 | v1.1.1 是否支持 | 解析结果 |
|---|---|---|
| `bobvane/hermes-code-agent/plugin` | **支持** | `git_url = https://github.com/bobvane/hermes-code-agent.git`，`subdir = "plugin"` |
| `https://github.com/bobvane/hermes-code-agent.git#plugin` | **支持** | `git_url = https://github.com/bobvane/hermes-code-agent.git`，`subdir = "plugin"`（`#` fragment 分支） |
| `https://github.com/bobvane/hermes-code-agent/tree/main/plugin` | 支持（附加发现） | `git_url = https://github.com/bobvane/hermes-code-agent.git`，`subdir = "plugin"`（忽略 ref 段） |

两种要求的形式都得到同一结果：clone 仓库、稀疏检出 `plugin/`、从 `plugin/plugin.yaml` 读 manifest、安装为 `hermes-code-agent`。

## 4. 安装流程与安装包边界

- `_install_plugin_core(identifier, ...)`（`plugins_cmd_install.py:515-666`）：
  1. `git_url, subdir = _resolve_git_url(identifier)`；
  2. `tmp_clone = <tempdir>/clone`；`_clone_plugin_repo(tmp_clone, git_url, revision, subdir)`（`plugins_cmd_git.py:219-258`）：`git clone --depth 1 --filter=blob:none --no-checkout <url> <clone>`，随后 `_restrict_checkout_to_subdir` 写入 `info/sparse-checkout` 仅 `/<subdir>/`（`:208-217`），再 checkout HEAD；
  3. `tmp_target = _resolve_subdir_within(tmp_clone, subdir)` → `tmp_clone/plugin`；
  4. `manifest = _read_manifest_for_install(tmp_target)`：只在**子目录内**查找 `plugin.yaml`/`hermes-plugin.yaml` 等（`plugins_manifest._MANIFEST_NAMES`），校验失败则报错；
  5. `plugin_name = manifest["name"]`（缺失才回退 `subdir` 末段或 repo 名）→ `hermes-code-agent`；`target = _plugins_dir() / plugin_name`；
  6. 扫描 `tmp_target`（只扫子目录树，安全扫描结果见阶段三：safe，2 low）；能力探测（若 manifest 声明 `provides_*`；本插件无声明）；
  7. `publish_plugin(tmp_target, target, ...)` → `pm.client.sync_venv(... StagedUpdate(staged=tmp_target, target=target) ...)`：把 **staged（即 `plugin/` 子目录整棵树）** 发布为 `plugins/hermes-code-agent`；
  8. 安装元数据（source = `https://github.com/bobvane/hermes-code-agent.git#plugin`、revision、pinned 等）写入宿主 `plugins/.install-metadata.json`（不在插件目录内）；`_copy_example_files` 仅处理插件目录内 `*.example`（本插件无）。

**实际进入安装目录的内容**（= 仓库 `plugin/` 子目录的全部文件，随 git 跟踪）：

```
plugins/hermes-code-agent/
├── plugin.yaml
├── __init__.py
├── skill/SKILL.md
└── tests/test_plugin.py
    tests/test_sdk_compat.py
```

- 仓库根 `docs/`（PLAN、archive、REPORT-*）、`README.md`、`.gitignore` **不进入**安装目录。
- **需注意**：`plugin/tests/` 在子目录内，因此会被一并安装（不是仅运行文件）。这不影响扫描（safe）与加载（Hermes 只读 `plugin.yaml`/`__init__.py`），但若要求「安装包只含运行文件」，最小调整是把 `tests/` 移到仓库根 `tests/`（并调整 `ROOT = parent.parent / "plugin"`）；本阶段只读未改，留待下一阶段决定。
- 子目录安装无 `.git` 目录（clone 的 `.git` 只在临时 clone 根，发布的是 `plugin/` 子目录，不含 `.git`）——这正是 update 走「重新 clone」路径的原因（见 §5）。

## 5. 更新、禁用、卸载行为

### 更新（`hermes_cli/plugins_cmd_update.py`）

- `cmd_update` → `update_one` → `_update_one_locked` → `_pull_plugin_update(target, ...)`（`:25-56`）：
  - 若 `plugins.entries.<name>.pinned` 为真 → 拒绝，提示用 `install <source> --force --ref <SHA>` 重新固定。
  - 若 `target/.git` **不存在**（子目录安装正是如此）：读取 `.install-metadata.json` 中的 `source`（= `https://github.com/bobvane/hermes-code-agent.git#plugin`），调用 `_reclone_plugin_update(target, source, revision, ...)`（`:59-98`）：用 `_install_plugin_core(source, force=True, ...)` 重新 clone/稀疏检出 `plugin/` → 校验 manifest `name` 未变（变了报错要求显式重装）→ `_carry_user_files(target, staged, ...)` 保留用户自有配置/数据 → 原子替换目录 → 记录新 revision；扫描规则同安装（caution 需 `--force` 或交互确认，dangerous 永远阻止）。
  - 若新版本声明新 capabilities，会触发 update 时重新同意（`_update_one_locked` 后半）。
  - revision 相同 → 输出 `Already up to date.`。
- **结论**：支持 `hermes plugins update hermes-code-agent`（需要网络/git 访问 GitHub，走代理时同现有规则）；也可直接再次 `hermes plugins install bobvane/hermes-code-agent/plugin --no-deps` 覆盖安装。
- 注意：`--ref <SHA>` 安装会记为 pinned，之后 update 拒绝，需按提示重新 `install ... --force --ref <新SHA>`。

### 禁用（`hermes_cli/plugins_cmd.py:934-950`）

- `cmd_disable` → `_activate_key(key, enable=False)`：只把插件从 `plugins.enabled` 允许列表移出（并加入 disabled 列表）；**不删除插件文件、不卸载**；运行中 Gateway 需 reload/重启才卸载运行时组件（T0/T1，REPORT-05）。若插件正在其他 profile 运行且未 `--force` 会被拒绝（`PluginRunsProfile`）。

### 卸载（`hermes_cli/plugins_cmd_remove.py:109-121, 124+`）

- `cmd_remove(name, force=...)` → `_remove_user_plugin(plugins_dir, name, target, force=force)`：
  - 目标 = `plugins_dir/<name>`（`_require_installed_plugin` 限定为已安装插件目录；清理逻辑只作用于该目录树，不递归到 `plugins_dir` 之外）；
  - 删除该插件目录树；清理该插件在 `plugins.enabled`/`disabled` 中的条目、`plugins.entries.<name>` 配置段、`.install-metadata.json` 中该插件记录；必要时清理仅属于该插件的 toolset 记录；
  - 存在 `profiles_run_elsewhere` marker 时拒绝，`--force` 绕过但不清 marker（REPORT-05：后续 profile 行为为源码推断，未实测）；
  - 不删除其他插件目录、不改其他插件配置；不触碰插件目录外的文件（目录链接/类别目录的边界由 `_deleted_with` 检查，若插件装在链接目录中按实际路径判定）。
  - 卸载是两阶段：T0 磁盘删除；T1 运行时卸载需 Gateway reload/重启（或重启后 `on_unload`）；本插件无 `on_unload`/线程/子进程，T1 仅涉及已注册 section/skill 随插件管理器卸载而移除（留阶段 4 实测）。

## 6. 是否具备进入真实安装测试的条件

**具备。** 依据：

- v1.1.1 源码明确支持 `owner/repo/subdir` 与 `<git-url>#subdir`；解析结果一致（`plugin`）；
- manifest 从子目录读取、名称取 manifest `name`（`hermes-code-agent`）、扫描只针对子目录树（阶段三已确认 safe/clean scan allowed）、静态 validate/manifest --check 已通过；
- update/disable/remove 均有对应源码路径（子目录安装无 `.git` → update 走 re-clone source 路径，不是缺陷）。

**进入阶段四前建议确认的两点（不阻塞，但需知情）**：

1. `plugin/tests/` 会被一起安装；若要严格「只装运行文件」，需把 tests 移到仓库根（本阶段只读未改）。
2. 阶段三遗留的临时文件边界问题已记录：后续实验（阶段四）临时文件只放项目目录内，且不把临时 `HERMES_HOME` 当 OS 隔离；本阶段未创建任何临时 HERMES_HOME。

**阶段四最小验证建议（另行审批）**：在临时/受控环境执行 `plugins install bobvane/hermes-code-agent/plugin --no-deps`（或本地 git 路径 + `#plugin` 形式）→ `list` → `enable` → 检查 `plugins/hermes-code-agent` 目录内容、skills_list/`skill_view("hermes-code-agent:workflow")`、真实会话 prompt section 渲染与 `PromptSession.cwd` 行为 → `update`（确认 re-clone 路径与 revision 记录）→ `disable` → `remove`（核对残留与 T1）；不在生产 Gateway 上直接做未经验证的实验。
