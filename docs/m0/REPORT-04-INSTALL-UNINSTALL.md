# M0 阶段报告 04 —— #13 安装/卸载基线核实

- 日期：2026-12-25（CST）
- 授权：仅 #13（#1/#2 通过、#12 通过；其余未授权）；临时 `HERMES_HOME=<T>/home`（`<T>` 在 scratch，已删除）+ 探针插件 `m0-inst`（git 仓库 `file://`，`register` 注册 1 个空 `pre_verify` 钩子并 `ctx.set_config("probe_flag", false)`，非实现代码）；venv runner。

## 事故披露（操作失误，须你批准清理）

实验中有两条命令漏设 shell 变量 `T`，导致 runner 以 `HERMES_HOME=/home` 运行了两次（约 18:25–18:28）：创建了 `/home/{.hermes-update-in-progress.lock,SOUL.md,audio_cache,cache,cron,hooks,image_cache,installs,logs,memories,pairing,plugins,sessions,skills}`、`/home/plugins/.install-*` 暂存（git clone 失败残留）。**未触碰 `/home/bobvane`、`/home/yjuan`，未触碰真实 `/vol1/hermes`**。清理命令因审批超时被阻止未执行；请批准删除这些由本实验误建的文件（仅上述 14 项，保留 `bobvane`/`yjuan`）。后续命令已改为在脚本内直接写绝对临时路径。

## R-19 安装 → enable → doctor/validate → disable → remove 实测

| 步骤 | 命令/设置 | 观察结果 |
|---|---|---|
| install | `plugins install file://<T>/src --no-deps` | 成功：`Plugin installed`，位置 `<T>/home/plugins/m0-inst`（含 `.git`）；`Plugin installed but not enabled`。**需要网络**：未设代理时 Hermes 自身 pm-runtime 依赖同步失败（`tls handshake eof` 下载 `tomli-w` wheel）；经 `https_proxy=http://192.168.2.5:7893` 重跑成功（约 7 s）。注：`--no-deps` 只跳过插件自身依赖同意，不跳过该 Hermes 自身同步 |
| list（安装后） | `plugins list` | `m0-inst │ not enabled │ 0.1.0 │ M0 │ git` |
| enable | `plugins enable m0-inst` | `→ Installing Python dependencies… ✓`；`✓ Plugin m0-inst enabled.`；耗时约 78 s，期间还自动拉取默认插件 `google`、`hermes-mobile-app-connector`、`qqbot`、`weixin` 到临时 home（`_default_plugins_installed`） |
| config.yaml（enable 后） | — | `plugins: enabled: [m0-inst] / disabled: []`；`plugins.entries.m0-inst.settings.probe_flag: false`（**单段键读写生效，印证 F-06 方案 1**） |
| doctor | `plugins doctor m0-inst` | `manifest: m0-inst 0.1.0 (standalone)`；`OK: runtime discovery, manifest parsing, import, and registration passed`；`registrations: 0 tool(s), 1 hook(s)` |
| validate（已安装目录） | `plugins validate <T>/home/plugins/m0-inst` | `Validation passed.`（含 `◆ Isolation — runs in the plugin host (plugins.isolation: host)`） |
| disable | `plugins disable m0-inst` | 成功；提示「No running gateway answered. If one is running, restart it for this to take effect」（输出给出 `hermes gateway restart` 提示行）；config → `disabled: [m0-inst]`、`enabled: [google, hermes-mobile-app-connector, qqbot, weixin]` |
| remove | `plugins remove m0-inst` | 成功：`✗ Plugin m0-inst removed from <T>/home/plugins`（✗ 仅为输出符号）；`plugins list` 不再显示；`config.yaml` 无 `m0-inst`；`.install-metadata.json` 无 `m0-inst` |

## R-20 卸载残留清单（#13 核心）

`remove` 之后在临时 home 全量查找含 `m0-inst` 的路径：
- **残留（唯一）**：`<T>/home/cache/plugin-update-locks/m0-inst.lock`（0 字节）。
- 已清除：`plugins/m0-inst/` 树（含 `.git`）、`.install-metadata.json` 条目、`.install-metadata.json.lock`（存在但为空）、`config.yaml` 的 `enabled/disabled/entries.m0-inst`。
- 探针未创建 `plugin-data/`（其 `ctx.set_config` 写入 `config.yaml` 的 `settings`）；临时 home 的 `plugin-data/hermes-mobile-push` 来自默认插件安装，与探针无关。
- gateway 约束：临时 home **无运行中 gateway** 时 `disable` 与 `remove` 均成功——这只证明「无 gateway 时 POSIX 可执行」，**不能证明有运行中 gateway 时无需先停**（见 U-03 更正）；`disable/enable` 会尝试通知在跑的 gateway 重载（`hermes_cli/plugins_activation.py:195-226`：`reload_gateway_plugins`，未应答则提示重启）；`remove` 直接删树，Windows 上若文件被运行中进程占用，则把树移到 `<HERMES_HOME>/cache/plugin-pending-delete` 并在下次启动清理（`hermes_cli/plugins_cmd_remove.py:53-76`）。
- **未验证（U-03）**：有真实 gateway 正在服务时的 live reload / `on_unload` 表现、Windows 占用树的 pending-delete 路径（本机 POSIX；本项无 gateway 实跑）。

## R-21 清理与真实环境复核

- 已删除 `<T>` 及 scratch 标记。
- `/vol1/hermes/config.yaml` sha256 `6dc080e4…`、`.env` sha256 `a21f5227…`、`projects.db` mtime 1798170315、`gateway.pid` 1798177777、`gateway.sock` 1798177782、`plugins/`（`.install-metadata.json`、`.install-metadata.json.lock`、`google`、`hermes-mobile-app-connector`、`qqbot`、`weixin`）均与基线一致；gateway 17835 存活。
- 未读 `projects.db`/`state.db` 内容；未写实现代码；未改 Hermes 核心。上述 `/home` 误建项已获批准并完成清理（见文末补充 4）。

## 结论 / 待评审

- **M0 #13：通过**（安装/enable/doctor/validate/disable/remove 实际行为与残留清单已实测）。
- 发现待评审：F-07 建议把「卸载后残留 `cache/plugin-update-locks/<id>.lock`（0 字节/无清）」写进验收口径（卸载清理承诺明确不负责该文件，或向 Hermes 报告）；F-08 `enable` 会顺带下载/安装默认插件与依赖，**首次 enable 在无外网时失败或很慢**（需代理），应记录为已知运维条件；U-03 有 gateway 时的 live 行为待（若你批准）补测。
- 按授权边界在此停止；F-06 单段键名已按评审写入 PLAN/DESIGN/README v1.20（`docs/PLAN.md` §29、DESIGN §7）。


## 评审后补充（v1.21）

1. **U-03 措辞更正**：原句「POSIX 上卸载不要求先停 gateway」超出证据。本轮无运行中 gateway，仅证明无 gateway 时 disable/remove 成功；有运行中 gateway 时是否拒绝 remove、是否触发 `on_unload`、旧模块是否驻留、`--force` 行为，均**未验证**，以 M0 #22 为准待授权实测。
2. **F-07 源码补充**：`cache/plugin-update-locks/<plugin>.lock` 由 `hermes_cli/plugins_auto_update.py:35-54` 的 `plugin_update_lock()` 通过 `auth._file_lock` 创建，供 gateway auto-apply / CLI update / Desktop / dashboard 多进程更新互斥（`_LOCK_WAIT_SECONDS` 忙时抛 `PluginOperationError`）。未在源码中找到删除该锁文件的逻辑；后续 update 同 id 复用同一路径。插件卸载不删它；验收记录路径+性质，不宣称文件系统零残留。
3. **F-08 归类**：`enable` 触发依赖同步 + 默认插件安装属 Hermes 运维条件（区分插件自身 install/enable、首次默认插件安装、依赖同步三件事）。**评审澄清**：`--no-deps` 跳过的是插件自身 Python 依赖同意/安装（并保持未启用），不是 Hermes 自身的 `hermes-pm-runtime`/source-update 依赖同步；原 R-19 把无代理下载 `tomli-w` 失败归为「依赖同步失败」未区分两层，特此更正。
4. **/home 误建项清理（已获用户批准并执行）**：清理前逐项核对 14 项均为 `root:root`、创建时间 Dec 26 18:25–18:28，`/home/plugins` 为空目录，`/home/bobvane`（bobvane:Users, Dec 16）与 `/home/yjuan`（Nov 19 2025）为原有目录。仅删除清单中 14 项（无通配符）。清理后 `ls -la /home` 仅余 `bobvane`、`yjuan` 两项，复查 14 项均不存在。真实 `/vol1/hermes` 未触碰。
