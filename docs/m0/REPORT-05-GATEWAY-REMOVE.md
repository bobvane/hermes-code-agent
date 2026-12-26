# M0 阶段报告 05 —— #22 运行中 gateway 的 remove/--force 与 on_unload

- 日期：2026-12-25（CST）
- 授权：仅 #22（E-1/E-1b/M1/实现代码未授权）；临时 `HERMES_HOME=<T>/home`（scratch，已删除）+ 探针插件 `m0-gw`（`plugin.yaml` + `register(ctx)` 记录事件到 `M0_GW_LOG`：`ctx.on_unload` 回调 + 1 个空 `pre_verify` 钩子；非实现代码）。真实 gateway 未触碰。
- 运行中 gateway：在临时 home 里用 runner 起 `gateway run`（后台任务，pid 2306275；socket `<T>/home/gateway.sock`；日志 `No messaging platforms enabled.`；未启用任何平台/端口，与真实 gateway 的 9120 无冲突）。插件在网关进程内注册：事件 `{"ev":"register","pid":2306275}`。

## R-22 `disable` / `enable`（gateway 运行中）

| 操作 | 输出（关键行） | 事件日志（M0_GW_LOG） |
|---|---|---|
| `plugins disable m0-gw` | `⊘ Plugin m0-gw disabled.` + `The running gateway reloaded its plugins and unloaded m0-gw; platform hooks it already wired up stay until a gateway restart` | `on_unload`（pid 2306275，网关内触发） |
| `plugins enable m0-gw` | `✓ Plugin m0-gw enabled.` + `Gateway reloaded plugins — active in the running gateway now: hooks.` | `register`（pid 2306275，同网关进程重新注册） |

结论：**disable/enable 通过控制 socket 触发网关 `reload-plugins`**（`hermes_cli/plugins_activation.py:195-226` → `gateway/control_socket.py:825-833`），`disable` 立即在网关内执行 `on_unload`。

## R-23 gateway 运行中、无 marker 时 `remove`

- 命令：`plugins remove m0-gw` → **rc=0**，输出 `✗ Plugin m0-gw removed from <T>/home/plugins`。
- 删除后检查：`plugins/m0-gw/` 消失；`.install-metadata.json` 无该条目；`config.yaml` 无 `m0-gw`；gateway 进程仍存活（`kill -0 2306275` alive）。
- **`remove` 当时 `on_unload` 未触发**（事件日志在 remove 前后不变）；随后用控制 socket 显式 `reload-plugins`（`query_gateway_control(<T>/home,"reload-plugins",{"home":...})` → `{"reloaded": true, ...}`）才出现 `on_unload`（pid 2306275）。
- 结论：**仅 gateway 正在运行/已加载插件并不会拒绝 remove**；remove 成功后旧模块仍驻留在网关进程，需 `reload-plugins`（或重启）才卸载并触发 `on_unload`。

## R-24 拒绝条件与 `--force`（marker 场景）

在 `<T>/home/profiles_run_elsewhere/work.json` 写入 `{"plugin":"m0-gw","since":...}`（`profiles_run_elsewhere.py` 文档：marker 路径 `<hermes root>/profiles_run_elsewhere/<profile>.json`，`plugin` 字段指明归属插件；判定函数 `plugins_cmd.py:136-150` `_refuse_while_running_profiles`，`plugins_cmd_remove.py:204-221`）：

| 操作（marker 存在时） | rc | 输出 | 状态 |
|---|---|---|---|
| `plugins remove m0-gw` | **1** | `Error: Cannot remove plugin 'm0-gw' while it is running profile 'work' elsewhere. Turn it off for profile 'work' first, or pass --force.` | 插件目录仍在、配置未变 |
| `plugins disable m0-gw` | **1** | `Error: Cannot disable plugin 'm0-gw' while it is running profile 'work' elsewhere. …` | 未变 |
| `plugins remove m0-gw --force` | **0** | `✗ Plugin m0-gw removed from …` | 插件目录/配置/元数据已清除；**marker 文件 `work.json` 仍在**（未被删除）；gateway 仍存活 |

结论：**“运行中拒绝”的真实触发条件是 `profiles_run_elsewhere` marker，而不是 gateway 进程本身**；`--force` 可越过拒绝，但**遗留 marker 不清理**（该 profile 仍被宿主视为「在别处运行」，后续宿主会拒绝运行该 profile，直到手动删除 marker / 由对应插件解除——本次只观察 marker 保留，未测其后续后果）。

## R-25 清理与真实环境复核

- 结束临时 gateway：`SIGTERM` → 日志 `Shutdown context: signal=SIGTERM …`，进程退出；复查无残留 `gateway run`（临时 home）进程；`ss -ltnp` 只有真实 gateway 17835 在 9120。
- 删除 `<T>` 与 scratch 标记。
- 真实环境：`config.yaml` sha256 `6dc080e4…`、`.env` a21f5227…、`projects.db` mtime 1798170315、`gateway.pid` 1798177777、`gateway.sock` 1798177782、`plugins/` 列表同基线；真实 gateway 17835 存活、未执行任何 disable/remove/restart。
- 未读 `projects.db`/`state.db` 内容；未写代码；未改核心。

## 未验证 / 边界（更新 U-03）

- **U-03 残余**：Windows `cache/plugin-pending-delete` 路径未实跑（无隔离 Windows 环境）。
- 本次临时 gateway **无 messaging platform**：`platform hooks it already wired up stay until a gateway restart` 这句行为未实测（仅网关自身输出）；真实带平台适配器的 gateway 上 remove/disable 的 live 行为未测。
- marker 被 `--force` 遗留后的宿主行为（该 profile 被拒运行）为源码语义推断，未实跑。

## 结论

- **M0 #22：通过**（拒绝行为、`--force`、`on_unload` 与模块驻留均已实测；拒绝条件被修正为 `profiles_run_elsewhere` marker 而非 gateway 运行本身）。
- 需评审并入 PLAN/DESIGN（已写 v1.22 §31）：① 卸载验收对 `on_unload` 的期望（`disable` 触发；无 marker 的 `remove` 不立即触发，需 reload/重启）；② `--force` 遗留 marker 的边界；③ `#22` 验收描述与 `#9` 对齐。
