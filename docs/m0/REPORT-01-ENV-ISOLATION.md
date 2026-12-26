# M0 阶段报告 01 —— 实验环境与隔离条件核实

- 日期：2026-12-25（会话时区 CST）
- 计划基线：PLAN v1.17（commit `4213467`，README 后续 `baadc68`）
- 依据许可：用户 2026-12-25 正式批准开始 M0；本阶段仅做环境/隔离核实；**E-1 / E-1b 未批准且未访问**（未读取 `projects.db`/`state.db` 内容，只做 stat 元数据）。

## R-01 Hermes 基线确认

| 项 | 值 | 证据 |
|---|---|---|
| 版本 | Hermes Agent v1.1.1 (2026.9.24) · stable · local `4f19896848cf` | `hermes --version` |
| 源码 commit | `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec`，tag `v1.1.1` | `git rev-parse HEAD` / `git describe --tags` |
| 安装目录 / 方式 | `/vol1/hermes/hermes-agent`，git | `hermes --version` |
| Python / OpenAI SDK | 3.14.9 / 2.54.0 | `hermes --version` |
| 真实 HERMES_HOME | `/vol1/hermes`（gateway pid 17835，`--external-supervisor`） | `gateway.pid` 内容 |

结论：**通过**。与 PLAN §14 记录的 v1.1.1 基线一致。

## R-02 真实环境快照（实验前）

- `/vol1/hermes/config.yaml`：sha256 `6dc080e45bf02e626a5ef42616a2267fa994d286a87e1f2902707e0b6f289c42`，mtime 1798177749，size 138209
- `/vol1/hermes/.env`：sha256 `a21f522741338c87184c6f0fb27e832d3dfa722198821a34c6bae14507c6865f`，mtime 1797496685，size 28031
- `/vol1/hermes/projects.db`：mtime 1798170315，size 73728（仅 stat，未读内容）
- `/vol1/hermes/gateway.pid` mtime 1798177777；`gateway.sock` mtime 1798177782
- `/vol1/hermes/plugins/`：`.install-metadata.json`、`.install-metadata.json.lock`、`google`、`hermes-mobile-app-connector`、`qqbot`、`weixin`
- `/vol1/hermes/plugin-data/`：`hermes-mobile-push`
- 真实 gateway 进程：pid 17835（`hermes_cli/main.py gateway run --external-supervisor`，`hermes_home=/vol1/hermes`）

## R-03 临时 HERMES_HOME 隔离（读路径）

临时目录：`/vol1/hermes/cache/scratch/m0-stage1-7SnaO9`（下称 `<T>`），`HERMES_HOME=<T>/home`。

| 操作 | 结果 | 证据 |
|---|---|---|
| `config path`（runner 见 R-04） | 输出 `<T>/home/config.yaml` | 命令输出 |
| `config get display.language` | `en`（未读取真实配置） | 命令输出 |
| temp home 自动生成目录/文件 | `<T>/home/{SOUL.md,audio_cache,cache,logs,memories,pairing,plugins,sessions,skills,source-checks,…}`，全部在 `<T>` 内 | `find` 输出 |

依据：`hermes_constants.get_hermes_home()` 顺序为「context override → `HERMES_HOME` 环境变量 → 平台默认」（`hermes_constants.py:250-257`）。

结论：**通过**（CLI 的读写路径都落在临时 HERMES_HOME）。

## R-04 【发现】新 HERMES_HOME 用 `hermes` 启动器直接运行会失败

用默认启动器 `HERMES_HOME=<T>/home hermes --version` 时输出：
- `hermes: no dependency environment is committed for this install; run 'hermes pm repair'`
- 并打印 `hermes: source-update completion failed: dependency sync for this data root failed; next attempt in …s`

后续 `config path` / `plugins list` 等仍带该警告。原因：store 启动器按安装状态目录 `installs/<key>` 找已提交依赖环境（`pm/environments.py:55-56`、`gateway_launcher_viability.py` 注释），新 HERMES_HOME 下没有该记录（真实 `installs/2eae3202f9315954` 为 1.8 GB，不适合复制）。temp home 的 `source-checks/2eae3202f9315954.json` 记录了该次失败（identity.home 指向 `<T>/home`，head=4f19896848cf）。

**可用的隔离运行方式**（本阶段后续实验采用）：
```
HERMES_HOME=<T>/home \
  /vol1/hermes/installs/2eae3202f9315954/environments/980048d9a6a540f482c60e7e1b8b1e4f/venv/bin/python \
  -I -c 'import sys, runpy; sys.path.insert(0,"/vol1/hermes/hermes-agent");
         sys.argv=["hermes"]+sys.argv[1:]; runpy.run_module("hermes_cli.main", run_name="__main__")' <args>
```
（即直接用已提交依赖环境的 venv python，不经过 store 启动器的「未提交依赖环境」门槛；不写入真实 installs 状态）。

结论：**存在风险/需在后续阶段沿用 runner**；不修改 Hermes 核心。需评审确认：后续 M0 用该 runner 是否符合「隔离实验」要求（或需先研究合法的 installs 状态引导方式）。

## R-05 临时 home 内的插件工具隔离

在 `<T>/dummy-src` 建了无行为探针插件 `m0-probe`（`plugin.yaml` + 空 `register(ctx)`，非实现代码）：

| 操作 | 结果 |
|---|---|
| `plugins validate <T>/dummy-src` | `✓ loadable`、`✓ capability probe — register() ran in isolation`、`Validation passed.`（9 项全通过） |
| `plugins doctor <T>/dummy-src` | `OK: runtime discovery, manifest parsing, import, and registration passed` |
| `plugins install <T>/dummy-src`（绝对路径） | **失败**：被当成 GitHub 简写，尝试 `git clone https://github.com/vol1/hermes.git`（网络尝试，失败；落点在 `<T>` 内暂存目录） |
| `plugins install file://<T>/dummy-src --no-deps --enable`（git 初始化后） | 成功，安装到 `<T>/home/plugins/m0-probe`；提示 `Plugin installed but not enabled`（`--enable` 未使其 enabled） |
| `plugins list` | 显示 `m0-probe  not enabled  0.1.0`（仅 temp home） |
| `plugins remove m0-probe` | 成功；`<T>/home/plugins/` 仅剩 `.install-metadata.json(.lock)`；`<T>/home/plugin-data/` 自始至终不存在 |

结论：**通过**（临时 home 中插件 validate/doctor/install/remove 均隔离，未创建 `plugin-data`）。

## R-06 清理与真实环境复核

- `rm -rf <T>` → `temp removed`。
- 清理后真实环境（与 R-02 对比，排除实时被宿主写入的 `state.db`）：
  - `config.yaml` sha256/mtime/size 同 R-02；
  - `.env` sha256/mtime/size 同 R-02；
  - `projects.db` mtime/size 同 R-02；
  - `gateway.pid` / `gateway.sock` mtime 同 R-02；
  - `plugins/`、`plugin-data/` 列表同 R-02；
  - gateway 进程 17835 仍存活（`kill -0` 通过）。
- **说明（非实验影响）**：`state.db` mtime 在实验期间变化一次（1798273158→1798273251），原因是宿主当前会话本身在写该 SQLite（本对话在运行）；不是实验写入。后续隔离检查以 `config.yaml`/`.env`/`projects.db`/`gateway.*`/`plugins`/`plugin-data` 为准，或选静止时段观察 `state.db`。

结论：**通过**。

## R-07 触碰真实环境清单

- 未修改 Hermes 核心源码（未写入 `/vol1/hermes/hermes-agent`）。
- 未改真实 `config.yaml`/`.env`/`plugins/`/`plugin-data/`，未动真实 gateway。
- 未读取 `projects.db`/`state.db` 内容（仅 stat），未使用 `persistence_assembly`（E-1 未批准）。
- 未写入任何实现代码。
- 唯一副产物：scratch 下已删除的 `<T>`。

## 本阶段发现/待评审确认

1. **F-01**：新 HERMES_HOME 用 `hermes` 启动器直接运行会报 `no dependency environment is committed`，并触发一次 source-update dependency sync 失败记录；后续 M0 需要确认采用 R-04 的 venv runner（或其它不触碰真实环境的方式）运行 CLI/钩子/会话类实验。
2. **F-02**：`plugins install` 只接受 catalog 名 / Git URL / `owner/repo`；本地目录需用 `file://`（或本地 git URL）；`--enable` 非交互下未自动启用，后续实验需显式 `plugins enable`。
3. **F-03**：真实 `state.db` 被宿主当前会话持续写 → 不能把它的 mtime 作为隔离判据。

## 本阶段结论

- 阶段 1（环境与隔离核实）：**通过**（附 F-01 需评审确认后续运行方式）。
- 下一阶段建议：M0 #1/#2（`pre_verify` 同步阻塞与 payload）、#12（manifest/config_schema 校验）、#13（安装/卸载基线）在临时 HERMES_HOME + 临时项目中进行；等待评审确认 F-01 后继续。
