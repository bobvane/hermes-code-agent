# hermes-code-agent 开发计划（v1.26）

> 状态：**调研阶段**（已吸收多轮外部评审 + 已按 Hermes v1.1.1 复核），尚未编码。**目标基线：Hermes v1.1.1。**本文只写**定位、约束、原则、决策、里程碑与验收口径**；实现细节在 `docs/DESIGN-DRAFT.md`，M0 核实后再定稿。

## 1. 定位

**Hermes 的默认软件工程工作流增强层**（纯插件）：让 Hermes 把已有的编程能力组织成一条默认工作流，而不是做一个「自动测试插件」：

1. 理解项目（AGENTS.md、项目结构）→ 2. 分析需求 → 3. 制定计划（`/plan`）→ 4. 按项目规范改代码 → 5. 自动验证修改 → 6. 按错误修复 → 7. 独立审查 → 8. 更新必要文档 → 9. 保存任务进度 → 10. 确认交付。

**为什么是这一层**：同一个模型在 Claude Code 里更强，差异在外壳（harness）——① 项目约定每轮注入；② 编辑后反馈自动回灌；③ 工具授权不打断工作链；④ 压缩/续做保住长任务；⑤ 子代理并行。Hermes ①③④⑤ 和 lint、验证执行器、checkpoints、hook 系统**都已经有**，多数只是默认关闭或没串起来。插件做三件事：**接线**、**体检**（只读给建议，不代改）、**规则集**（捆绑技能）。

**与内置 `verify_on_stop` 的关系**：Hermes 已有被动「证据台账」（记录模型是否跑过验证、收尾时提醒），但**从不自己跑测试**。插件的增量是「不需要模型多花一轮去决定要不要跑」。是否真值得，由 §12 对照实验决定；不达标只发布体检 + 规则集。

## 2. 硬约束与边界

两条硬要求：**以 Claude Code（等靠前开源客户端）规矩为蓝本**；**绝不修改 Hermes 核心**，可装可卸、卸载后 Hermes 与项目回到装之前的样子。

**三条项目级原则**（新增，写进评审清单）：

1. **安全优先于自动化**：任何自动执行、文件修改、Git 操作、外部访问，都不能为追求自动化绕过 Hermes 原有的权限控制。
2. **验证必须有证据**：没有真实测试退出码、没有匹配当前工作区的文件指纹，就不能把任务记为「已验证」。
3. **插件不能成为新负担**：不得显著增加延迟、Token 消耗与用户操作次数；每个自动化机制都要证明收益。

依赖分三层：

| 层 | 内容 | 规则 |
|---|---|---|
| (a) 公开插件接口 | **v1.1.1 新增官方 Python 插件 SDK `hermes_sdk`（beta，v1.1.0+；含 `pre_verify`/`pre_llm_call`/`system_prompt_section`/`command`/`cli_command`/`skill`/`settings`/`host_settings`/`tools.call`）——v0.1 优先用 SDK**，旧 `register(ctx)` API 作退路。hook：`pre_llm_call` / `pre_verify`（`post_tool_call`、`pre_tool_call`、`transform_tool_result` 等留待需要时）；`ctx.get_config`；`ctx.post_message`；`ctx.session_cwd()`；`ctx.register_skill`；`ctx.register_cli_command`；`ctx.register_command`（会话内斜杠命令）；`ctx.register_system_prompt_section`；`ctx.on_unload`；`ctx.dispatch_tool` | 只用这些 |
| (b) **例外 E-1：只读项目绑定数据（状态：待用户批准）** | `persistence_assembly.open_persistence_reader`（在 `plugin_api.json` 白名单内，但属持久化内部接口、非稳定公开 API）读会话行；`sqlite3` 只读打开 `$HERMES_HOME/projects.db`（非公开 API 的数据层耦合）；`hermes config get <key>` 或只读解析 `config.yaml` | **显式例外，尚未批准**（见 §2.1 审批记录）：Hermes 公开插件 API（含 v1.1.1 的 SDK）**没有**「会话→项目」接口；不用它无法实现生效铁律。约束：① 全部集中在唯一适配模块 `project_binding.py`；② 只读、失败即未激活；③ 列/版本探测 + 版本兼容契约测试；④ 版本变化只导致「不激活」、不影响 Hermes；⑤ 将来有公开项目 API 就切回 |
| (c) 禁止 | 任何其他 Hermes 内部模块 import；写 Hermes 全局配置/源码；用 `ctx.state` / `plugin_data_dir()` 存状态 | 永不 |

### 2.1 例外审批记录（硬约束的变更必须留痕）

| 编号 | 内容 | 状态 | 批准人 / 日期 | 若被否决的退路 |
|---|---|---|---|---|
| E-1 | 只读 `persistence_assembly.open_persistence_reader` + 只读 `projects.db`（集中在 `project_binding.py`）以取「会话→项目」 | **待批准**（技术可行性已核实，仅允许 M0 只读验证；项目约束审批未通过；未批准前不得写入实现） | — | 无公开 API 可替代；只能改为按 `cwd` 判项目，但那会推翻生效铁律 → 需另行决策 |
| E-1b | E-1 的**备用**读取方式：只读 sqlite `state.db` 读会话行（`sessions.project_id`） | **待批准（同为非公开数据层耦合，单独审批；不得因写在 M0 退路里就视为已授权）** | — | 无 E-1 则整个项目绑定失效 |

说明：E-1 **不是**公开 API，而是「只读、可失效、不影响宿主」的显式例外；兼容性承诺只覆盖公开 API，E-1 的失败模式是「不激活」而非报错。白名单允许 import ≠ 官方长期兼容承诺。**审批状态口径：技术可行性已核实 ≠ 项目约束审批通过 ≠ 允许正式实现**；文档任何位置不得把可行性表述为已批准。

工程纪律：**除白名单外零 import**（CI 用 `plugin_api.json` 静态校验）；**不写 Hermes 全局配置**；**fail-closed**（任何判定/读取失败 → 未激活或 `not_run`，不抛错、不影响回合）；**钩子里不做慢 I/O**（`pre_tool_call` 超时 fail-closed，v0.1 不注册）；**资源可回收**（`ctx.on_unload()` 终止子进程、清缓存）。

## 3. 状态边界与「卸载零残留」的定义

**卸载保证的口径（定死，v1.23 两阶段；M0 #22 实测）**：

- **T0 磁盘卸载**：`hermes plugins remove` 返回 0 → 插件目录、`.install-metadata.json` 条目、`config.yaml` 的 enabled/disabled/entries 消失。**T0 不等于运行时卸载完成**：在运行中的 gateway 上（无 marker）实测 remove rc=0、gateway 存活、**`on_unload` 未触发**、旧模块/钩子注册仍驻留在 gateway 进程内。
- **T1 运行时卸载完成**：宿主执行卸载（`disable` 触发的 gateway `reload-plugins`、显式 `reload-plugins`、或 gateway 重启）→ gateway 内 `on_unload` 执行，插件停掉自有回收线程等运行组件。**T1 才是「插件运行组件零残留」的判定时点**。
- **T1 零残留不能只凭 `on_unload` 被调用认定**：还须核对（a）插件拥有的线程/子进程均已停止并回收；（b）待回收 leader 的最终 `state`（`reaped`/`lost`/`abandoned`）。若 `on_unload` 时仍有 `pending` leader → 记 `leader_reap_on_unload_unresolved`，属**已知边界**（宿主进程存活期间可能遗留 zombie），不能计入「运行时零残留」或宣称回收完成。**且 `abandoned` 不得与 `reaped`/`lost` 等同看待**：`reaped` = 已回收；`lost(reaped_elsewhere)` = `ECHILD` 表明已被其他路径回收；`abandoned(capacity|timeout)` 只表示放弃继续跟踪，**不能证明 leader 已回收**——T1 检查到 `abandoned` 时必须另有独立证据证明对应进程已不存在且无遗留 zombie（如 `/proc/<pid>` 不在或 `waitid` 显示已无该子进程），否则仍计为**未解决的回收问题**，不得判零残留。**独立证据须防 PID 复用并覆盖整个进程组**：不能只凭 `/proc/<pid>` 不存在；须先比对原进程身份（至少 `pid` + `/proc/<pid>/stat` 第 22 字段 `starttime`，可加 `pgid`；原 leader 的 `starttime` 在 Popen 成功后即记录），不一致即视为原进程已不存在而非「复用同名 PID 的活进程」；同时扫描整个进程组（`/proc/*/stat` 的 `pgrp == 原 pgid` 且 `state != Z`，配合前述身份规则）确认无其他成员残留，不得只查 leader 就推断全组无残留。
- **承诺统一为**：「磁盘卸载（T0）→ 宿主 reload/重启后运行时卸载（T1）」两步完成；**不承诺 `remove` 返回即运行时零残留**（旧模块驻留属 Hermes v1.1.1 行为，见 M0 #22）。在 T0→T1 之间，插件自身保证不依赖常驻来收尾：子进程/线程均有界（≤60 s 回收线程最迟 T1 `on_unload` 停止，见 §6）；验收/报告在 T1 检查零残留，README 写明用户需在 remove 后让 gateway reload 或重启（`disable`→`enable` 也会触发 reload）。
- **「零残留」= 插件运行组件零残留（T1 时点）**——插件目录、`plugin-data/`、插件起的线程/子进程、以及它对 Hermes 配置/数据的一切改动全部消失；**不包含**项目里由模型按规则集写入的 `.hermes/code-agent/*.md` 与 `docs/` 等**用户项目文档**（它们是项目数据，不算插件残留，卸载不删；要完全还原项目目录由用户自己删即可）。**也不包含 Hermes 宿主自己管理的缓存/锁文件**（F-07）：例如 `<HERMES_HOME>/cache/plugin-update-locks/<plugin>.lock`（0 字节）由宿主 `hermes_cli/plugins_auto_update.py:35-54` `plugin_update_lock()` 经 `_file_lock` 创建，用于 gateway 自动更新 / CLI / Desktop / dashboard 多进程更新互斥，卸载不删、后续更新同 id 复用；插件不擅删，验收只记录其路径与性质——**不得笼统宣称「卸载后 Hermes 文件系统零残留」**。

| 类别 | 位置 | 规则 |
|---|---|---|
| Hermes 全局状态 | `config.yaml`、`plugin-data/` | 插件**不写**（`hermes plugins remove` 不删 `plugin-data/`，用了就残留） |
| 项目级任务状态 | 项目内 `.hermes/code-agent/`（`current-task.md`、`decisions.md`、`verification.md`） | 由**模型按规则集写入**，插件本身不写；卸载**不删**这些用户文档 |
| 运行时缓存 | 进程内存 | TTL + LRU 有上限 |

## 4. 已定原则

- **生效铁律**：只对「已归属 Hermes 项目 + 项目已设目录」的会话生效；无项目归属完全不激活；装了插件的项目全局生效，不逐项目询问。
- **文档位置**：项目文档放项目目录内 `docs/`；文档维护契约＝关键节点更新 + diff 经用户批准，不自动重写；日常小知识走 Hermes memory。
- **checkpoints**：全局设置，插件**只检测并提示**，不代用户开启。
- **调研优先**：先 M0 契约核实 + 价值对照，假设不成立就改计划而不是硬写代码。

## 5. 生效判定（三级）

| 优先级 | 依据 | 处理 |
|---|---|---|
| 1 | 公开项目上下文 API（若核实存在且可用） | 首选 |
| 2 | 只读数据库：`sessions.project_id` → `projects.primary_path`（`SELECT primary_path FROM projects WHERE id=? AND archived=0`，与核心 `active_project_primary_path()` 一致；核心不回退 `project_folders`） | **仅技术可行性已核实（M0 只读可验证）；项目约束审批未通过；正式实现未获准（E-1 待批准，见 §2.1）** |
| 3 | 无法确认 | **不激活**，并在诊断里写明原因 |

- **状态口径**：技术可行 ≠ 审批通过 ≠ 允许实现。未获 E-1 批准前，上表第 2 行仅作为 M0 调研与退路决策依据，不得进入实现。
- 永不改成按 `cwd`/git 根目录自动激活（破坏生效铁律）。
- **项目稳定标识（测试命令配置的键）**：`project_id` 是 Hermes 数据库内的标识，删项目重加/换 `$HERMES_HOME`/换机器可能变。`autotest_commands` 的键按顺序匹配：**`project_id` → 项目 `slug` → 主目录绝对路径**（`primary_path`），首个命中为准；诊断里显示命中哪个键并警告「用 id 写的键在项目重建后可能失效」。M0 验证 `project_id`/`slug` 的生成与重建后是否稳定。
- **本机 v1.1.1 已核实**：`state.db.sessions` 有 `project_id` 列且当前会话有值；`projects.db` 有 `archived`、`primary_path`（表结构相对 v1.0.5 未变，只新增了 `project_agents` 等 4 张表）。
- 路径 `resolve()` 后必须是目录；列缺失/版本变化 → 不激活；`PRAGMA table_info`/`user_version` 探测 + CI schema 契约测试。
- 缓存：按 `session_id` 内存缓存，**短 TTL + 主动失效**（每次 `pre_llm_call` 复核项目是否仍存在/未归档/目录仍在；任何一项变了立刻失效），不只靠 TTL。
- **子代理项目身份**：`delegate_task` 子会话若没有 `project_id` 则不激活（fail-closed）；只有核实过的继承关系才继承项目身份，**不凭相同 `cwd` 推断**（M0 验证子会话归属字段）。

## 6. 自动测试：v0.1 采用「同步验证」方案（架构决策）

评审指出后台方案（防抖/单飞/代际/running/stale/第二通道）复杂度高且存在「任务已结束、测试还没完」的缺口。**v0.1 决定改为同步验证**，把复杂度留给以后：

- 在 `pre_verify`（收尾闸门）里直接跑该项目**用户显式配置的快速测试**，硬超时显著小于钩子超时（默认 **20 s**，可配，上限留余量）。
- 退出码 0 → 放行；非 0 → `continue` 回灌摘要，模型修复后再验证（`max_repair_rounds`，默认 2，同时受宿主 `max_verify_nudges`=3 约束）。
- 超时 → 回灌「测试超时，请你自己用 `terminal` 跑完整测试并修复」（顺带走宿主审批）。
- 不跑探测命令：探测结果只在诊断里作建议；**只跑用户按项目显式配置的命令**（`autotest_commands`：键可为 `project_id` / `slug` / 主目录绝对路径 → argv 列表，按 id→slug→路径首个命中；未列出的项目不执行）。**配置优先级与错误**：高优先级键存在但值无效（空列表、非 `list[str]`、非法键值）时禁止回退到低优先级键，视为配置错误 → `not_run(config_invalid)`（诊断与当轮提示，不执行任何命令）；只有高优先级键不存在才继续匹配。未命中任何键属于未启用验证 → `skipped(no_command)`（不记 `not_run`）。诊断只显示命中键、可执行文件名与脱敏后的参数摘要，不完整回显可能含敏感信息的 argv。
- **删除 v0.1 的**：基线机制（会吞掉首次编辑引入的失败；改为报告全部失败，并提示模型判断是否与本次改动有关）、`fast_command`（占位符注入风险 + `pytest <源文件>` 收集不到测试会以退出码 5 误判失败）、后台防抖/单飞/代际、`post_tool_call` 记账（`pre_verify` 的 `changed_paths` 已足够）、人工测试记账（只跑一个用例/`| tail`/`|| true` 都会造成假通过；只信插件自己子进程的退出码）。
- 状态拆分：**执行状态**（queued/running/completed）与**验证结果**（pass/fail/timeout/stale/not_run）分开；`running` 不许当通过；`not_run` 明确标记未验证，不假装测过。
- **轮数语义（写清楚）**：`max_repair_rounds = N` 表示「最多 N 次修复机会」→ 自动验证最多发生 N+1 次：初始验证（`attempt=0`）→ 失败回灌（`attempt` 变 1）→ 修复后第 1 次复验（`attempt=1`）→ … → 修复后第 N 次复验（`attempt=N`）；`attempt > N` 时不再验证。宿主 `agent.max_verify_nudges`（默认 3）是另一个天花板。
- **指纹为准（并写清边界）**：`pass` 的承诺只有两条——「测试命令退出码 0」+「被监控文件集合（`changed_paths` + 测试配置清单）前后指纹一致」；**不承诺整个工作区无其它外部修改**（监控集合外的变化不在此列）。TOCTOU：指纹是尽力而为的完整性校验，**不是安全沙箱**（不防恶意并发替换）。M0 核实 `changed_paths` 真实覆盖（是否含删除、未跟踪、目录级变更）。测试前记快照、测试后重算；不一致 → `stale`。组成：`changed_paths` + 项目根测试配置清单（`pyproject.toml`/`package.json`/`pytest.ini`/`tox.ini`/`setup.cfg`/`go.mod`/`Cargo.toml`）。**存在性也是指纹的一部分**：快照对监控集合每个路径记录「存在性 + 内容 SHA-256」，不存在记 `absent`；测试配置清单即使文件缺失也必须记录 `absent`，测试期间新增/删除配置或文件 → 快照不同 → `stale`。**路径安全**：每个路径先 `resolve()`（解析符号链接）并断言位于项目根内部（`relative_to`，Windows 用 `normcase`）；越界/穿越（`../`）/指向项目外的符号链接 → 拒绝并 `not_run`。**正常删除**：`changed_paths` 里的文件在测试前后均不存在时记为 `absent`（不是错误、不降级）；测试前存在、测试期间被删除属于指纹变化 → `stale`；**读取失败**（权限等非不存在错误）才 `not_run`。**完整性**：改动文件一律做内容 SHA-256（不只看时间戳/大小，防止改回原大小或还原时间戳误判一致）；总读取预算默认 8 MB，超预算 → `not_run`（绝不因此算 `pass`）。指纹只做本地文件 stat/读，不做网络与数据库 I/O。
- **同步验证在钩子里的耗时**：`timeout_seconds` 默认 20 是待 M0 实测后的暂定值（受 `plugins.hook_callback_timeout` 默认 30 s 与多插件先到先得影响）；M0 必做压力测试：正常完成 / 超时 / 测试再起多个子进程时超时能否全部回收 / 正常退出后是否残留同组后台进程（有则清理并在状态里标注）/ 两会话同时验证互不阻塞不串结果 / 卸载无残留。**进程回收的能力边界**：POSIX 杀整个进程组 + 正常退出后再扫一次组内残留；清理前不提前回收主进程（用 `waitid(WNOWAIT)`/等价机制让 leader 保持 zombie，避免 PGID 在清理前被复用），在 leader 未回收窗口内扫描并清理同组残留后再 reap（**清空判据不能用 `killpg(pgid, 0)`**——zombie leader 会使其恒成功；改用「leader 已退出 + 非 zombie 成员探测：Linux `/proc` stat 按最后一个 `')'` 稳健解析、macOS `ps`」；**探测能力缺失属启动前的平台前置检查** → `platform_unsupported`、不启动子进程，**没有「宽限期后算完成」**；运行中探测异常 → `incomplete(member_probe_error)`；**`PermissionError`/解析失败 = 探测不确定，不得当作无成员**；预算到点 `waitpid(WNOHANG)` 返回 0 → `leader_unreaped=True`/`incomplete=True`，登记 `LeaderRecord` + **有界后台回收线程**（200 ms、≤60 s、上限 4，超限 `tracking=deferred` 按 FIFO 补位，60 s 无位 → `abandoned(capacity)`）；**所有入口只走唯一 `try_reap()`**（全局锁、幂等、`ECHILD → lost(reaped_elsewhere)` 不算失败）；**回收保证只在插件进程存活期间成立**——提前卸载/禁用若仍有 `pending` 记录，记 `leader_reap_on_unload_unresolved`，此后 leader 退出可能留 zombie，属已知边界（不只发生在 60 s 后）；`reaped` 与 `incomplete` 严格区分）。清理失败/超时（≤2s）不得抛异常，记 `cleanup_incomplete`；已知仍有残留时不得判 `pass`。**自行 `setsid()` 逃出新会话的子进程无法追踪**（不在保证范围内，不做 cgroup 级保证，文档写明；验收的硬要求只覆盖**原进程组内**无残留）。Windows 不在此列（v0.1 不支持）；Windows 大小写/路径规范化只作为独立兼容性单测，不涉及自动执行。实测后写死默认值。
- **资源边界（硬约束）**：**整个 `pre_verify` 回调有总预算**（`deadline = min(timeout_seconds, hook_timeout − 5 s)`，默认钩子 30 s → 总预算 ≤ 25 s；其中指纹每次 ≤ 2 s、进程回收/输出线程 join ≤ 2 s、测试命令用剩余时间）；stdout/stderr **以 `stderr=STDOUT` 合流为单一有序流**，只保留一份头 10 行 + 尾 30 行（不是两条流各自缓冲），裸文本总上限 **256 KB（stdout+stderr 合计）**，中间丢弃并标截断，到上限后继续排空管道防子进程阻塞；脱敏在最终保留的 head/tail 摘要上统一执行（跨读取块保留 carry-over，避免敏感串被分块漏检，仍属尽力而为）；采集失败不影响超时回收；**绝不把完整输出存进内存**；指纹读取 ≤ 8 MB、`changed_paths` 最多 200 条、单条路径 ≤ 4096 字符；**并发**：进程内全局最多 2 个验证子进程、同一项目同一时刻 1 个（超限本次 `not_run`，原因 `busy`）；子进程可追踪、超时必回收；内存摘要 ≤ 4 KB。
- **滚动尾缓冲（有界）**：头部缓冲（前 10 行，≤64 KB，写满即停）与尾部环形缓冲（`deque` 始终保留**最近 30 行**、≤64 KB、单行先截 8 KB）合计在 256 KB 预算内；超限时中间输出**继续读出丢弃**，但滚动尾持续更新，所以摘要里的「尾 30 行」是程序**真正的最后 30 行**（未超限时输出全部）。
- **临时目录生命周期（HOME/TMPDIR）**：每次验证 `tempfile.mkdtemp(prefix="hermes-code-agent-")`，内含 `home/`、`tmp/`，仅经 env 传给本次子进程。`finish_run_tmp`：**回收完整** → `shutil.rmtree`；**回收不完整** → 本次**不删**；**只要目录仍存在（回收不完整，或回收完整但 rmtree 失败）就登记到进程内「待清理临时目录」**。之后每次验证结束与 `on_cleanup`/`on_unload` 重试删除（先确认该路径下无本插件登记的子进程）。删除/登记失败只记 `tmp_cleanup_failed` 诊断，**不把 `pass` 改成 `fail`**。登记列表随进程退出丢失（极端崩溃残留交给系统临时目录；文档写明 best-effort）。
- **判定优先级 = 实现顺序**：`fail(spawn_error) > timeout > not_run(fingerprint_unavailable，仅当 snap2 不可用且无更高优先级原因) > stale > fail(non_zero) > not_run(cleanup_incomplete) > pass`；**算完 snap2 不可用时不得提前返回**（否则会盖掉 spawn_error / timeout）。
- **钩子超时 ≠ 回调被终止（F-05，硬约束）**：Hermes 对 `pre_verify` 超时只是**放弃等待并 fail-open**（worker 不 join、不取消）；被放弃的回调线程可能继续运行。因此：① 插件绝不能依赖宿主超时来清理自己的子进程——验证子进程的生命周期只由插件自己的 `deadline`/`safe_reap` 管理，`deadline = min(timeout_seconds, hook_callback_timeout − 5 s)`（`hook_callback_timeout` 从配置读取，而不是假设 30 s）；**若 `hook_callback_timeout − 5 s ≤ 0`（用户把超时设成 ≤5 s）或算出的预算 ≤0 → 不启动子进程，直接 `not_run(budget_insufficient)` 并记诊断/当轮提示**（绝不让 0/负数预算进入执行流程）；② **同一项目单飞锁由 M3 策略层（closer）在回调入口获取、在清理全部完成后 `finally` 释放，覆盖整个回调**（含命令解析、M2 执行、子进程回收、临时目录处理）；M2 纯执行层不自己拿锁（由 closer 传入已持有的 lease 并断言）；若上一次被放弃的回调仍在运行（锁未释放），下一次回调直接 `not_run(busy)`，不得并发操作同一项目；③ 回调返回后留下的任何工作只能由插件拥有的有界回收（如 F-05 的 `LeaderRecord` 回收线程）完成，不得假设宿主会收尾。M0 #1/#2（R-09）实测：`hook_callback_timeout=1` + `sleep(3)` → 调用方 1.001 s 返回 `None` 并记 `timed out … skipping`，回调线程仍会跑完。
- **异常处理器自身不得再抛**：最外层 `except` 内 `log_exception()`、`safe_cleanup()`、`not_run_and_notify()` 各自再包 `try/except`，最坏只 `return None`。**M2 的 `execute_verification()` 异常边界覆盖整个函数**（含 `now()`、`resolve_command()`、`acquire_slot()` 与 `finally` 里的 `release_slot()`）；`Popen` 启动失败时 `pid` 未赋值 → **不得调用 `reap_group`**，仍返回 `fail(spawn_error)`。**`reap_group`/`finish_run_tmp` 的异常各自在内部消化**（`safe_reap(handle)` → `Reap(incomplete=True)`，不覆盖 timeout/spawn_error；`safe_finish_tmp()` → 只记 `tmp_cleanup_failed`，不改 `pass`），不得落到最外层变成 `internal_error`。**PGID 有效性不变量（硬性）**：**只有 `safe_reap()` 回收 leader**；`run_argv()` 禁用任何会回收 leader 的等待（`Popen.wait/poll/communicate`、`os.waitpid`），只能用 `os.waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 观察退出（leader 保持 zombie，PID/PGID 不被复用），因此进入 `safe_reap()` 时首次 `killpg` 前 PGID 一定有效；平台无 `waitid` → 判 `platform_unsupported`，**不得**退回「先 wait 再 killpg」。**唯一规范清理顺序**（`safe_reap`，全文档只此一套）：`killpg(pgid, SIGKILL)` → 循环 `waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 观察退出 + **非 zombie 成员探测**（Linux `/proc`、macOS `ps`；**不用 `killpg(pgid, 0)`**，zombie leader 会使其恒成功）发现成员则再杀（≤2 s）→ 最后 `waitpid(pid, WNOHANG)`；返回 0（leader 仍存活）→ `leader_unreaped=True`、登记 `LeaderRecord` + 有界后台回收线程（≤60 s），所有入口经唯一 `try_reap()`（锁 + 幂等）重试，永不阻塞 → **回收后绝不再 `killpg`**；无 `waitid` 的平台判 `platform_unsupported`（**不**退回先 wait 再 killpg 或 best-effort）。**`RunHandle` 强引用 `Popen` 对象直到 `safe_reap` 完成**（防止 `Popen.__del__`/`subprocess._cleanup` 提前回收 leader；实测不行则改 `posix_spawn`/`fork`）。**`safe_reap(handle)` 的终止语义**：只要 `pid` 存在——**不管子进程已退出、仍在运行、已退出未回收（zombie 且同组有子进程），还是 `run_argv` 中途抛错**——都必须主动 `killpg(SIGKILL)` 整个进程组 + 扫描同组残留（`waitid(WNOWAIT)` 窗口）+ 回收 leader，≤2 s；**不允许只等待/回收已退出进程而留下仍在运行的测试进程**；清理不完整时临时目录不删并登记重试。**`RunHandle`** 在 `Popen` 成功瞬间写入 `pid/pgid`（不依赖 `run_argv` 返回值）；`run_argv` 在返回前抛错时 `res is None`，照常 `safe_reap(handle)` + `safe_finish_tmp()` 并返回 `not_run(internal_error)`；所有兜底路径统一走 `safe_finish_tmp()`。
- **平台**：v0.1 同步自动验证**只支持 POSIX（Linux/macOS）**（`start_new_session=True` + 超时 `killpg(SIGKILL)` 杀整组）；**Windows 在 v0.1 明确不支持自动验证**（`not_run`，原因 `platform_unsupported`），Job Object 进程树回收放 M4——不做「只杀父进程当完整清理」。
- **状态不许被改写**：`fail`/`timeout`/`stale`/`not_run` 任何情况下不得转成 `pass` 或隐藏。**状态区分（v1.18 起 F-04）**：`skipped/not_applicable`（未激活、autotest 关闭、`attempt > max_repair_rounds`、未配置命令 `no_command`）只记诊断、不当作未验证；**Hermes 的 `coding` 标志降为参考信号，不再作为门控**（不因 `coding=false` 跳过；激活仍严格按 §5 项目归属铁律）——M0 #1/#2 实测 `coding` 依赖宿主工作区识别（需项目标记/代码文件、cwd 非 `$HOME`/`TMPDIR`、`TERMINAL_CWD` 指向），会把文档型仓库等静默漏掉；`not_run` 只用于「本应验证但无法执行/结果不可信」：`busy`、`platform_unsupported`、`backend_unsupported`、`fingerprint_unavailable`、`config_invalid`、`internal_error`、`cleanup_incomplete`。**当轮可见**：出现 `stale`/`not_run` 时，插件当场用 `ctx.post_message`（SDK：`ctx.session.post`）向当前会话发一条短提示「自动验证未完成（原因：stale/not_run/…），本次未验证」——不靠下一轮；`/code-agent status` 同时显示最近结果。若 M0 发现钩子线程里 `post_message` 不可用，则退路是 `pre_verify` 返回 `continue` 让模型在回复中注明「未验证」（仅在 `max_repair_rounds` 未耗尽时），仍不行则文档如实说明只在诊断可见。**状态只在当前插件进程生命周期内保留**，重启/重载后不保证可查（不承诺跨重启持久化）。
- **异常边界**：整个 `pre_verify` 外层捕获所有 `Exception`（`Popen`、输出采集线程、`reap_group`、`fingerprint`、`post_message` 等任何未预期异常），不得冒泡影响 Hermes 回合或对话；`Popen` 启动失败归 `fail(spawn_error)`，执行器内部异常归 `not_run(internal_error)` 并按状态表尝试当轮可见提示；清理失败/超时记 `cleanup_incomplete` 且不抛异常；所有分类与注入测试见 DESIGN-DRAFT §4 与 M0 清单 #33。
- **已知运维条件（F-08，M0 #13 实测）**：`hermes plugins enable <id>` 不只是启用——它还会做 Python 依赖同步并可能下载/安装**默认插件**（实测临时 home 首次 enable 用时 ~78 s，自动装了 google / hermes-mobile-app-connector / qqbot / weixin；`plugins install` 本身也会做依赖同步，未设代理时 `tls handshake eof` 失败，经 `192.168.2.5:7893` 代理成功）。因此验收与运维说明必须区分三件事：① 插件自身 install/enable；② Hermes 首次初始化的默认插件安装；③ **`--no-deps` 只跳过「插件自身 Python 依赖」的同意/安装（并保持安装后未启用），不跳过 Hermes 自身的 pm-runtime/source-update 依赖同步**——实测带 `--no-deps` 仍会下载 `hermes-pm-runtime` 依赖 `tomli-w`（无代理时 `tls handshake eof` 失败，经 `192.168.2.5:7893` 成功）。无外网环境下首次启用会失败/很慢，属 Hermes 已知条件，不算本插件缺陷。
- **安全模型（写进 README，不夸大）**：跑测试就是在执行项目里（可能由模型刚写）的代码；子进程用 **argv 参数列表、不经 shell**；最小环境变量白名单为 `PATH`、`LANG`、`LC_ALL`、`VIRTUAL_ENV`，每次验证创建**临时 `HOME`/`TMPDIR`** 只传给子进程（不继承宿主 `HOME`、`PYTHONPATH`、`PYTHONHOME`、`LD_*` 等）；`PATH` 仍决定同名可执行文件，启动前用 `shutil.which` 解析 `argv[0]` 并在诊断记录；按名称剥离 `*_API_KEY`/`*_TOKEN`/`*_SECRET` 只是最小化暴露，**不是完整凭据隔离**（可能遗漏其他敏感变量）。**这不是沙箱**——挡不住读项目文件/写项目外文件/访问网络/执行项目代码；只跑用户显式为该项目授权的命令；非 `local` 终端后端不跑；超时杀进程组；`autotest_commands` 与任何命令都走**同一个**命令校验与执行入口。
- 后台/异步执行、`transform_tool_result`、`post_tool_call` 触发等全部推迟到 v0.2，是否引入由 M0 实测（钩子能否安全阻塞 ~20 s、worker 槽复用风险）决定。

## 7. 其余模块

- **纪律注入**：`register_system_prompt_section`（新会话冻结，渲染函数可用会话信息判定激活）+ `pre_llm_call` 每轮动态复核激活并注入一行提醒（压缩后靠它兜底）。
- **AGENTS.md（不重造，明确分工）**：Hermes 原生已把项目上下文文件注入系统提示——v1.1.1 源码 `agent/prompt_builder.py`（与 v1.0.5 行为一致）：AGENTS.md 按「git 根 → cwd」目录链加载（每目录 `AGENTS.override.md` > `AGENTS.md` > `agents.md` 首个非空）、再 CLAUDE.md（cwd）、`.cursorrules`；20k 字符上限（超长头尾截断）；写 AGENTS.md 是受保护路径需用户批准；`hermes --ignore-rules` 可整体关闭。**插件不重复实现**：① 插件自带规则集走 `register_skill`；② 插件系统提示段只加「规则集 + 项目 AGENTS.md 位置」指引；③ 因链到 cwd 为止，若会话 cwd 不在项目根内（例如 `/root`），项目根的 AGENTS.md 可能没被加载 → 提示模型去读 `<primary_path>/AGENTS.md`。M0 核实：注入时机、与插件系统提示段的先后、子代理是否继承、cwd 与项目根不一致时的实际行为（`hermes --in DIR` 等）。
- **任务生命周期**：规则集要求模型在关键节点维护 `.hermes/code-agent/`（当前任务/决策/验证记录）——保长任务、压缩恢复、断点续做；**这是「模型按规则遵守」，不是插件保证的能力**，插件只提示路径、不代写；验收要求「新任务建立记录 / 决策写入 / 验证后更新 / 模拟压缩后仅凭文件恢复」，测不稳就不把它宣传成已实现的能力。
- **配置体检 + 双诊断入口**：`hermes code-agent status`（插件/配置/版本/环境）与会话内 `/code-agent status`（激活状态、项目、目录、开关、最近验证结果与失败类型）；体检只读列建议项（checkpoints、审批策略、自动压缩、`max_verify_nudges`、auto-lint）+ 可复制命令，**不代改**。全局 checkpoints 读取用 `hermes config get` 或只读解析 `config.yaml`（`ctx.get_config` 只读插件自己的命名空间），提示文案为「当前 Profile 的全局配置未启用」。
- **多代理协作（规则层，不做调度器）**：角色（Explorer 只读 / Implementer / Reviewer / Tester）、文件所有权（同一文件串行；不同文件可并行；Git 操作由主代理统一执行）、只读探索可并行；**子代理可负责独立任务，但最终项目状态、测试验证与 Git 操作必须由主代理统一确认**（子代理无 `project_id` 时不激活；主代理须自己复验子代理的改动）；写进规则集与验收。
- **捆绑技能**：规则集为单一来源；v0.1 仍不注册 `pre_tool_call`。

## 8. 配置（v0.1 精简为 7 项）

| 键 | 默认 | 说明 |
|---|---|---|
| `workflow_enabled` | `true` | 是否注入纪律 |
| `workflow_level` | `remind` | `off`/`remind`/`strong`。`strong` = **仅提示级**更严格（要求先给计划再改代码），不具强制执行或权限封锁能力（v0.1 不注册 `pre_tool_call`） |
| `autotest_enabled` | `true` | 收尾是否跑同步验证 |
| `autotest_commands` | `{}` | **按项目**：键 `project_id` 或 `slug` 或主目录绝对路径 → argv 列表（如 `["pytest","-q"]`）；按 id → slug → 路径顺序首个命中；**高优先级键存在但值无效 → `not_run(config_invalid)`，禁止回退低优先级键**；未列出不执行（`skipped(no_command)`）；诊断只显示命中键与脱敏摘要 |
| `autotest_timeout_seconds` | `20` | 同步验证超时（受钩子超时约束） |
| `autotest_max_repair_rounds` | `2` | 修复后复验次数上限 |
| `advisor_enabled` | `true` | 配置体检 |

其余（`executor`、`allow_detected_command`、`fast_command`、`debounce`、`docs_contract` 等）v0.2 再按实测开放。

## 9. 验收（在 v1.0 基础上新增）

- [ ] 两个会话同项目同时编辑：测试结果不串（同步方案下天然隔离，需测试钉住）。
- [ ] 测试期间外部修改文件（绕过工具）：指纹不一致 → `stale`，不标通过。
- [ ] 插件不宣称沙箱隔离（README 明示边界）。
- [ ] 子代理编辑：按 §5 的继承规则验证（无 `project_id` 即不激活）。
- [ ] 验证结果异步产生时用户可见（v0.1 同步方案下不适用；v0.2 若引入后台必须有 `post_message` 通知）。
- [ ] 运行中卸载：无遗留后台任务、子进程与回调副作用；注意 v1.1.1 起 `hermes plugins remove` 会拒绝删除正在运行的 profile 里的插件（需先停 gateway 或 `--force`），验收步骤按此写。
- [ ] 命令为 argv、不经 shell（注入用例：文件名含 `; rm -rf` 等不执行）。
- [ ] 兼容性矩阵：当前基线 Hermes v1.1.1（v1.1.1 源码已复核）；最低/最高支持版本经 CI 验证后写死 `requires_hermes`；不支持版本明确拒绝或降级。
- [ ] 指纹路径安全：`../`、指向项目外的符号链接、被删除/被替换的文件 → `not_run`，不读项目外文件；Windows 路径规范化/大小写差异作为**独立兼容性测试**（不启动子进程，与 Windows 自动验证执行能力区分）。
- [ ] 指纹完整性：改动文件改回相同大小（或还原时间戳）但内容不同 → 指纹不一致（`stale`/重跑），不误判一致；超读取预算 → `not_run`。
- [ ] 轮数语义测试：`max_repair_rounds=2` 时验证最多发生 3 次（初始 + 2 次修复后），第 4 次（`attempt>2`）不再触发。
- [ ] 任务状态规则有效性（场景测试）：新任务建立记录、决策写入 `decisions.md`、验证后更新 `verification.md`、模拟压缩后仅凭文件恢复任务；测不稳则该能力不作为已实现宣传。
- [ ] 同步验证压力测试（M0 产出）：超时后多子进程全部回收、正常退出后同组残留进程被清理、两会话并发互不串、卸载无残留。
- [ ] Windows：v0.1 只验收「正确返回 `platform_unsupported`、不启动任何测试子进程」；Job Object 进程树管理是 M4 的事，不是 v0.1 准入条件。
- [ ] 删除文件与存在性：`changed_paths` 含已删除文件（前后均 absent）→ 指纹记为 absent、正常继续（不降级 `not_run`）；测试期间新增/删除文件（含 `pytest.ini`/`package.json`/`go.mod` 等测试配置清单文件）→ 快照不同 → `stale`；权限错误 → `not_run`；越界/符号链接逃逸 → 拒绝。
- [ ] 配置优先级：高优先级键存在但值无效（如 `project_id` 配置非法、`slug` 合法）→ `not_run(config_invalid)`，不得静默执行低优先级命令；诊断不回显完整敏感 argv。
- [ ] 异常边界：注入 `Popen`/输出线程/`reap_group`/第二次 `fingerprint`/`post_message` 异常与回收超时 → 钩子不抛出、不破坏对话，按 `fail(spawn_error)` / `not_run(internal_error|fingerprint_unavailable|cleanup_incomplete)` 落地并尝试当轮可见提示。
- [ ] 进程组生命周期：POSIX 正常退出与超时路径在 leader 未回收（`WNOWAIT`/等价）窗口内清理同组残留，PGID 复用竞态有压力测试；清理失败记 `cleanup_incomplete` 且不判 `pass`。
- [ ] **PGID 不变量**：静态扫描 `run_argv` 模块无 `.wait(`/`.poll(`/`.communicate(`/`waitpid(`；只有 `safe_reap` 回收 leader；无 `waitid` 平台判 `platform_unsupported`、不回退先 wait 再 killpg。
- [ ] 清理保证范围：硬要求只覆盖**原进程组内**无残留；`setsid()` 逃逸后代属已知边界（文档与 README 写明），验收不要求、也不宣称全进程树清理。
- [ ] 清理顺序唯一：实现与测试 spy 显示 `killpg(SIGKILL)` → `waitid(WNOWAIT)` 观察/再杀循环 → `waitpid` → 之后无 `killpg`；不存在「无 waitid 退回 best-effort」分支；**清空判据不是 `killpg(pgid, 0)`**（用非 zombie 成员探测；**探测不可用 = 平台前置检查失败 `platform_unsupported`，不启动**；运行中探测异常 = `incomplete(member_probe_error)`）。
- [ ] `leader_unreaped` 语义：预算到点 `waitpid(WNOHANG)` 返回 0 → `incomplete=True`、登记待回收列表并重试，`reaped` 与 `incomplete` 分开；`leader_unreaped` 时临时目录不删、正常退出不判 `pass`。
- [ ] `/proc` 解析稳健性：`comm` 含空格/右括号、退出竞争（ENOENT）均不误判、不崩溃；**`PermissionError`/解析失败判「探测不确定」，不得跳过当无成员**（无证据到预算 → `incomplete=True`）。
- [ ] 待回收 leader 的后台回收线程：唯一入口 `try_reap()` 全局锁 + 幂等（并发调用只转换一次状态，`ECHILD → lost` 不算失败）；容量 4 超限 `deferred` FIFO 补位、60 s 无位 `abandoned(capacity)`；**提前卸载时仍有 pending → 记 `leader_reap_on_unload_unresolved` 并写明属已知边界**（不只 60 s 后才可能遗留）；`on_unload` ≤1 s 停止、60 s 超时记 `leader_reap_abandoned`。
- [ ] Popen 生命周期：`RunHandle` 持有 `Popen` 强引用直到 `safe_reap` 完成；期间其它会话/GC 新建销毁 `Popen` 不会提前回收本 leader；不符则改 `posix_spawn`/`fork` 方案。
- [ ] 输出采集：stdout/stderr 单管道合流顺序正确、头 10/尾 30 行来自同一合流流、256 KB 合计上限、超限排空防死锁、跨读取块敏感串脱敏有效。
- [ ] `skipped/not_applicable` 与 `not_run` 区分：未激活/关闭/轮数耗尽/未配置命令只记诊断（**不再因 `coding=false` 跳过**，`coding` 只记入诊断作参考）；本应验证但环境限制/配置错误/内部异常必须记 `not_run` 并触发当轮提示（或 M0 确认的退路）。
- [ ] `stale`/`not_run` 当轮可见：当前会话收到一条「未验证」提示（或 M0 确认的退路），且 `/code-agent status` 显示原因。
- [ ] M2 纯产出：M2 模块/验收范围内**不存在** `pre_verify` 钩子、`continue` 返回、`post_message` 调用（静态扫描 + 接口测试）；M3 才接线。
- [ ] 判定优先级与实现顺序一致：spawn_error + snap2 不可用 → `fail(spawn_error)`；timeout + snap2 不可用 → `timeout`；正常退出 + snap2 不可用 → `not_run(fingerprint_unavailable)`；stale 优先于 non_zero。
- [ ] 异常处理器自身故障：`log_exception`/`safe_cleanup`/`not_run_and_notify` 各自抛错时钩子仍只返回 `None`、不冒泡。
- [ ] 滚动尾缓冲：100 MB 日志下摘要头部 10 行 + **真正最后 30 行**，内存占用 ≤ 256 KB 预算。
- [ ] 临时目录生命周期：完整回收即删除；回收不完整保留并登记重试；`on_cleanup`/`on_unload` 重试；删除失败只记 `tmp_cleanup_failed`，`pass` 不变 `fail`。
- [ ] M0 报告按 A/B/C/D 分类给出结论（A 全部通过、C 全部通过或明确砍掉 auto-test、B 每项写明退路），不允许「有退路但无结论」。
- [ ] **F-07**：卸载验收清单写明插件组件（目录、`.install-metadata.json` 条目、`config.yaml` 的 enabled/disabled/entries）均已清除，并**记录**宿主锁 `cache/plugin-update-locks/<id>.lock` 作为非插件残留（不要求删除、不宣称绝对零残留）。
- [ ] **F-08**：区分「插件 install/enable」「Hermes 首次默认插件安装」「依赖同步」三者，并记录无外网时首次 enable 失败/慢的现象。
- [ ] **F-04**：`coding=false` 但项目已绑定 → 仍执行自动验证（若启用且配置了命令）；`coding` 只出现在诊断里作参考。
- [ ] **F-05（两个独立场景）**：① **正常预算**：插件 `deadline = min(timeout_seconds, hook_callback_timeout−5 s)` 先于宿主超时到期 → 插件主动结束子进程、回收进程组、释放锁，**在宿主放弃等待之前完成清理**（不出现宿主超时）；② **异常滞留**：人为让回调在子进程清理之后仍滞留（测试用 sleep/barrier）→ 锁**不提前释放**，同一项目下一次回调得到 `not_run(busy)`；另测 `hook_callback_timeout ≤ 5 s` → 不启动子进程、`not_run(budget_insufficient)`。

其余验收沿用 v1.0（激活、纪律三档、`attempt` 从 0 起算、状态语义、脱敏截断、环境变量过滤、故障注入、LRU/TTL、卸载验收、钩子耗时）。

## 10. 里程碑（调整依赖关系）

- **M0 契约核实 + 价值对照**（**对真实环境只读**：不碰用户的真实 Profile/配置/仓库；需要安装、卸载、并发、钩子实跑的实验一律在**隔离的临时 `HERMES_HOME` + 临时 Profile + 临时测试项目**里做，测完删除临时目录）：逐条验证 `DESIGN-DRAFT.md` §9 的清单（含 v1.1.1 新增项：SDK 覆盖度、`in_delegated_child`、子代理身份）；重点先核对 **AGENTS.md 原生注入**（链、时机、子代理继承、cwd≠项目根）、**`pre_verify` 同步阻塞压力测试**、**异常边界注入与 POSIX 进程组生命周期（含 PGID 复用竞态）**、**`project_id`/`slug` 稳定性**、**子代理身份**；产出核实报告（每项标：已验证 / 未验证 / 不成立 / 存在风险 + file:line 证据）。**先做 4 组对照**：原版 Hermes / 开 `verify_on_stop` / 只在 `AGENTS.md` 写验证规则 / 最简同步原型。若前三种已够好 → 只发布体检 + 规则集。**M0 退出判定**见 DESIGN-DRAFT §9：50 项逐项标 A/B/C/D，**同一项同时在 A 与 C 时 A 优先**（A 失败即暂停项目、不进 M1；A 通过后 C 只由其余 C 项决定是否砍掉 auto-test）。
- **M1 基础工作流**（含规则集与任务生命周期，**可独立发布**）：激活、捆绑技能 `skill/SKILL.md`（规则集）+ 系统提示段/每轮提醒（`AGENTS.md` 走原生注入，不重造）、`/plan` 纪律、任务状态文件约定、体检、双诊断入口。
- **M2 验证执行器**（**可独立发布**）：纯产出层 `execute_verification(...) -> Outcome`——按项目配置的命令（含高优先级无效配置拒绝）、argv 解析与校验、同步执行、异常边界、超时/进程组清理与 PGID 生命周期、存在性快照/指纹、滚动尾有界输出与脱敏、可信状态机（`pass`/`fail`/`timeout`/`stale`/`not_run` 与 `skipped`）、临时目录生命周期、诊断；**不注册 `pre_verify`、不返回 `continue`、不发任何通知、不重试**；独立验证入口是只读诊断命令 `hermes code-agent test --dry`（或同口径 CLI，M0 后定名）。
- **M3 自动纠错闭环**（策略层 `closer`）：**唯一**注册 `pre_verify`、把 M2 的 `Outcome` 映射成指令的地方——`fail`/`timeout` → `continue` 回灌；模型修复后复验；`max_repair_rounds`/宿主 nudge 轮数控制；`stale`/`not_run` 的当轮可见提示（`post_message` → 退路 `continue` → 只诊断）与收尾消息；M2 的判定/清理/状态验收不依赖 M3。
- **M4 协作与发布**：多代理规范、文档契约、卸载与 Windows、CI/发布、性能与 Token 评估。
- **M5 长期能力（预留，不做）**：repo-map、任务断点恢复、多代理协调、独立代码审查、项目知识积累、变更影响分析。

v0.2 候选（不改核心）：Plan 锁（`pre_tool_call` 返回 `approve` 级而非 `block`，TTL + `/code-agent unlock`）、围栏检查（纯内存 O(1)）、收尾审查子代理（改动超阈值才触发）、后台测试/异步结果通知、`transform_tool_result` 贴 lint 诊断（最后做）。
不做：沙箱后端、`/ship` 闭环、auto-review 代理、任何写全局配置或改核心的项。

## 11. 效果评估（先于 M2 做，带数字门槛）

- 实验设计：4 组对照（原版 / 开 `verify_on_stop` / 只在 `AGENTS.md` 写验证规则 / 最简同步原型）+ 10～20 个小型编码任务（含故意引入的回归）；**固定模型、Harness 版本、环境与 Token 预算**；同一任务**配对比较**、每组重复 ≥3 次、**随机化执行顺序**。
- **控制变量**：四组必须使用**完全相同的测试命令、测试套件/覆盖范围、验证成功标准与超时**；成功/回归由外部评分器按隐藏测试判定，不采信模型自述；记录每组实际执行的命令与退出码；固定模型、Harness 版本、环境与 Token 预算，同一任务配对、重复 ≥3 次并随机化顺序。
- 指标：任务成功率、回归引入率、验证可信率、**人工干预次数**、Token 消耗、误报回灌率、收尾中位延迟。**统计口径**：除注明外均按「任务」计（每组重复取平均，同时报告最差值）；这是**工程准入实验**，不是统计显著性证明（10～20 任务 × ≥3 次只够判方向）；「假通过率为 0」仅表示**实验样本内未观察到假通过**，不宣传为所有失败路径的绝对证明。
- **Go / No-Go 数字门槛**（对照「原版」；不满足即不发布 auto-test，只发体检 + 规则集）：
  - 任务成功率（按任务计、对重复取平均）：**不得低于原版**（非劣效），且满足「绝对提升 ≥ 10 个百分点」或「原版已 ≥ 90% 且新版 ≥ 原版」；回归引入率不得高于原版。
  - 验证可信率：标 `pass` 的结果 **100%** 可复现为真通过（出现一条假通过即不达标）。
  - 人工干预次数：不得增加。
  - Token：每任务平均增幅 ≤ 20%；**明显变慢的定义**：某任务平均耗时或 Token 相对原版增加 > 30%，这类任务占比 ≤ 50%。
  - 延迟：收尾中位延迟 ≤ +5 s；硬上限受钩子预算约束。
  - 误报回灌率（测试通过却标失败/超时）：≤ 5%。

## 12. 风险与规避

接口漂移（白名单 + 零其他 import + CI 校验 + 降级 no-op；上一版同名插件就死于内部 API 漂移）；钩子超时（`pre_verify` 有界 30 s fail-open，同步验证硬超时 20 s 并受 `pre_tool_call` 教训——钩子里不做异常 I/O）；自动执行项目命令的安全边界（§6 安全模型，README 明示非沙箱）；指纹读取与钩子预算（只 stat 小文件）；激活缓存陈旧（主动失效）；卸载残留（不写 `plugin_data`、`on_unload` 回收；**宿主 `cache/plugin-update-locks/<id>.lock` 不属插件残留、不删、验收记录（F-07）**；**运行中 gateway 下 `remove` 不触发 `on_unload`、旧模块驻留至 reload/restart；`--force` 不改 marker 文件（其后续 profile 拒绝属源码推断、未实测）**（M0 #22））；多 `pre_verify` 插件先到先得（短消息、可被覆盖）；噪声（Hermes 曾因噪声默认关掉 `verify_on_stop`）。数据层只读耦合属例外 E-1（集中在 `project_binding.py`，变化 → 不激活）；输出与资源：有界采集（256 KB 裸文本、排空防死锁）、摘要 ≤ 4 KB、全局并发 ≤ 2、指纹 ≤ 8 MB；Windows 在 v0.1 不支持自动验证（Job Object 放 M4）；激活缓存 TTL + 主动失效。

## 13. 工程与 CI

仓库根即插件目录；`plugin.yaml` 用 manifest v2（`manifest_version: 2`、`api_version: 1`、`requires_hermes`、扁平 `config_schema`、`config_keys: [checkpoints, agent.max_verify_nudges]`，无 `entry` 字段）。`pytest` 全部用 `tmp_path` 隔离 `HERMES_HOME`；静态 AST 契约测试（禁止非白名单 Hermes import、`ctx.set_config`、`ctx.state`、`plugin_data_dir()`、写 `config.yaml`；`sqlite3.connect` 必须 `mode=ro`）；CI 跑 `pytest` + 有 `plugin_api.json` 时做白名单校验 + 可选 `hermes plugins validate` 冒烟。


## 14. Hermes v1.1.1 复核结论（相对 v1.0.5）

已按本机 v1.1.1（`4f19896848cf`）源码核对。**仍然成立的假设**：hook 超时（`hook_callback_timeout` 30 s；`pre_verify` 等有界 fail-open，`pre_tool_call` fail-closed）；`pre_verify` payload（`session_id/platform/model/coding/attempt/final_response/changed_paths`）；`pre_llm_call`、`post_tool_call` payload；`pre_verify` 的 `attempt` 从 0 起算；`AGENTS.md` 注入仍为「git 根 → cwd」目录链（`prompt_builder.py` 未变）；`checkpoints.enabled` 默认 `False`；`verify_on_stop` 默认 `False`、`max_verify_nudges=3`；`sessions.project_id` 列仍在；`projects` 表结构不变（只新增 `project_agents`、`project_active_by_profile`、`profile_repos`、`discovered_repos` 表）；`plugin_data_dir()` 仍跨 remove 保留；`config_keys` / `requires_hermes` / 扁平 `config_schema` 仍在。

**需要注意的新变化**：
- **官方 Python 插件 SDK `hermes_sdk`（beta，v1.1.0+）**：新插件推荐写法；`register(ctx)` 成「legacy（继续支持、无移除日期）」。SDK 已覆盖我们需要的全部面（`pre_verify`→`ContinueTurn`、`pre_llm_call`→`AddContext`、`system_prompt_section`、`command`、`cli_command`、`skill`、`services.settings`、`services.host_settings`、`services.tools.call`、`setup` 的 `on_cleanup`）。→ v0.1 优先用 SDK；因是 beta，M0 先验证再定稿，留 legacy 退路。
- **`services.host_settings.get("terminal.backend")`**：公开只读拿终端后端（白名单里没有 `checkpoints`，它仍走只读配置）。
- **`hermes plugins remove` 会拒绝删除正在运行的 profile 里的插件**（需先停或 `--force`）→ 已写入验收。
- 新增 `ctx.in_delegated_child()`、`ctx.fork_origin()`、`ctx.register_subagent_observer()` 等，对子代理身份判定与观测有用（「不凭 cwd 推断项目身份」的原则不变）。
- 新增 `hermes pause`（estop）、hook 上下文 100k 字符上限 + spillover、manifest 新字段 `legacy_config_key` / `requires_auth`（本项目暂不需要）。
- 校验命令：SDK 插件用 `hermes plugins manifest <dir> --check` 与 `hermes plugins validate <dir> --require-sdk`。
- **例外 E-1 公开面现状**：v1.1.1 的 `plugin_api.json` 有 `persistence_assembly`（可读会话行），但**没有**「会话→项目」公开接口，SDK 也没有；`projects.db` 无公开读取途径 → E-1 已在 §2 写为需批准的显式只读例外。
- **Windows**：v0.1 同步自动验证不支持 Windows（Job Object 放 M4）。


## 15. v1.6 评审修订记录（2026-12-25）

- **P0-1 E-1 状态**：§2.1/§5 统一为三态口径（技术可行已核实 / 项目约束审批未通过 / 正式实现未获准），删除「当前已核实可用」的误导表述，未批准前仅允许 M0 只读验证。
- **P0-2 异常边界**：新增整个 `pre_verify` 外层异常边界与状态映射（`Popen`→`fail(spawn_error)`；输出线程/`reap_group`/指纹/`post_message` 异常不冒泡；执行器内部异常→`not_run(internal_error)`，清理失败→`cleanup_incomplete`），并列为 M0 独立验证项（DESIGN §9 #33）。
- **P0-3 POSIX 进程组生命周期**：清理前不提前 reap leader（`waitid(WNOWAIT)`/等价机制保持 PGID 不被复用），在未回收窗口内扫描清理同组残留后再 reap；清理 ≤2s、失败记 `cleanup_incomplete`、已知残留不判 `pass`；列为 M0 压力测试 #34。
- **P1-4 指纹存在性**：快照记录每个监控路径（含固定测试配置清单）的「存在性 + SHA-256」，缺失记 `absent`；测试期间新增/删除配置 → `stale`。
- **P1-5 输出采集**：明确 `stderr=STDOUT` 单管道合流、同一份头 10/尾 30 行、256 KB 为 stdout+stderr 合计、跨读取块脱敏 carry-over、尽力而为。
- **P1-6 `not_run` 状态机**：区分 `skipped/not_applicable`（未激活/关闭/非 coding/轮数耗尽/未配置命令）与 `not_run`（本应验证但 busy/platform/backend/fingerprint/config/internal/cleanup 原因）；伪代码全部路径显式记录，`not_run` 必须触发当轮可见提示（或 M0 确认退路）。
- **P1-7 配置优先级**：高优先级键存在但值无效时禁止回退低优先级键 → `not_run(config_invalid)`；诊断只显示命中键与脱敏摘要。
- **P1-8 环境变量边界**：白名单收紧为 `PATH/LANG/LC_ALL/VIRTUAL_ENV`，临时 `HOME/TMPDIR`，不继承宿主 `HOME/PYTHONPATH/PYTHONHOME/LD_*`；`PATH` 解析可执行文件并记录；明确不是凭据隔离/沙箱。
- **P1-9 对照实验**：四组统一测试命令/覆盖范围/成功标准/超时，外部评分器判成功，记录实际命令与退出码；零假通过仅限实验样本内表述。
- **P2-10/11 一致性**：M0 #18 移除 Windows 进程组（Windows 仅保留独立路径规范化单测与 `platform_unsupported` 验收）；明确 M2=可信执行/判定/状态（不回灌不重试）、M3=回灌/修复复验/轮数/可见提示闭环。


## 16. v1.7 评审修订记录

- **P0 M2/M3 职责拆分**：M2 = 纯产出 `execute_verification() -> Outcome`（不注册 `pre_verify`、不返 `continue`、不发通知、不重试，独立验证走只读 CLI）；M3 = 唯一策略层（注册 `pre_verify`、把 `Outcome` 映射为 `continue`/通知/`None`、轮数控制）。DESIGN §4 伪代码已拆成两段，验收加了「M2 纯产出」静态扫描项。
- **P1 输出尾部歧义**：新增**滚动尾缓冲**口径——头部缓冲（前 10 行 ≤64 KB，满即停）+ 尾部环形缓冲（`deque` 始终保留最近 30 行、≤64 KB、单行截 8 KB），合计在 256 KB 内；中间输出继续排空丢弃，尾 30 行是真正的最后 30 行。
- **P1 临时 HOME/TMPDIR 生命周期**：回收完整即删；回收不完整不删、登记重试（下次验证结束 / `on_cleanup` / `on_unload`）；删除失败只记 `tmp_cleanup_failed`、不改 `pass`；崩溃残留属 best-effort（文档写明）。
- **P1 异常处理器二次故障**：`log_exception`/`safe_cleanup`/`not_run_and_notify` 各自 `try/except`，最坏只 `return None`；列入验收与 M0。
- **P1 判定优先级与顺序不一致**：伪代码改为「算完 snap2 不可用不提前返回」，按 `spawn_error > timeout > not_run(fingerprint_unavailable) > stale > non_zero > cleanup_incomplete > pass` 判定；验收加注入用例。
- **P1 E-1 备用方案审批范围**：新增独立行 **E-1b**（只读 sqlite `state.db` 会话行，待批准）；M0 #3 注明「仅技术可行性、不得视为已授权」，退路写在 M0 不等于批准。
- **P2 M0 清单完成判定**：37→41 项（v1.8–v1.16 再补 #42–#50，**现 50 项**；#12 已核实，见 `docs/m0/REPORT-03-CONFIG-SCHEMA.md`）；新增四类判定口径 **A 准入必须 / B 可降级 / C 决定产品范围 / D 仅信息**，以及 M0 退出条件（A 全过；C 全过或明确砍掉 auto-test；B 每项写明退路；附源码或实跑证据）。


## 17. v1.8 评审修订记录

- **M2 异常边界漏洞**：`execute_verification()` 的 `try` 改为覆盖整个函数（`now()`/`resolve_command()`/`acquire_slot()`/指纹/`Popen`/`reap_group`/`rmtree`/`release_slot` 全部在内），任何异常都转成 `Outcome` 不外抛；`Popen` 启动失败时 `pid` 为 `None` → **不调用 `reap_group`**，仍返回 `fail(spawn_error)`（M0 #42）。
- **M0 A/C 重叠冲突**：规则写死「A 优先」——同一项同时属 A 与 C 时先按 A 判（失败暂停项目、不进 M1），A 通过后该项不再触发 C 结论（如 #1）。分类说明与退出条件两处同步。
- **临时目录删除失败**：改为「回收完整但 `rmtree` 失败也登记到待清理列表」，下次验证结束、`on_cleanup`/`on_unload` 重试（M0 #43）。
- **文档同步**：DESIGN 抬头版本改 v1.8；模块表 `verifier.py` 改成纯产出层并新增 `closer.py`（M3 策略层）；M0 计数「38 项」改「41 项」并补 #42 #43（现 43 项）；README 补 E-1b 同为独立待批准的非公开数据层耦合。


## 18. v1.9 评审修订记录

- **M2 清理异常映射闭环**：伪代码 `finally` 改为 `safe_reap(res)` + `safe_finish_tmp(tmp, reap)`——`reap_group()` 抛错/超时只返回 `Reap(incomplete=True)` 并记诊断，**不覆盖** `fail(spawn_error)`/`timeout`/`not_run(cleanup_incomplete)`；`finish_run_tmp()` 抛错只记 `tmp_cleanup_failed` 并登记重试，**不把 `pass` 变 `internal_error`**；两者都不外抛。
- **计数统一**：设计草稿完成判定「41 项」→ **43 项**；PLAN 修订记录补注；§10 M0 退出判定已是 43 项。
- **#42/#43 分类写明**：#42（M2 全函数异常边界）归 B 类且为 **M2 发布硬前置**（不通过不得发布 M2，但不阻断 M1）；#43（临时目录删除失败重试）归 B 类可降级。
- 版本号同步 v1.9（PLAN / 设计草稿 / README）。


## 19. v1.10 评审修订记录

- **`run_argv()` 返回前异常的清理路径**：新增 `RunHandle`（`Popen` 成功即写 `pid/pgid`，不依赖返回值）；伪代码 `res = None` 初始化，`finally` 用 `safe_reap(handle)` + `safe_finish_tmp(tmp, reap)`——`run_argv` 在返回前抛错也能回收已启动的子进程、登记临时目录，并返回 `not_run(internal_error)`；`res is None` 不再触发 `UnboundLocalError`。
- **兜底路径统一**：最外层 `except` 的临时目录清理从直接 `try: finish_run_tmp(...)` 改为同一 `safe_finish_tmp(tmp, Reap(incomplete=True, error="aborted"))`，消除两套语义。
- **M0 清单 43 → 44 项**：新增 #44（`run_argv` 预返回抛错的注入测试），归 B 类且与 #42 同为 **M2 发布硬前置**；设计草稿完成判定计数与归类同步。（v1.11 补 #45；v1.12 补 #46，**现 46 项**）
- 版本号同步 v1.10（PLAN / 设计草稿 / README）。


## 20. v1.11 评审修订记录

- **P1 `safe_reap(handle)` 终止语义写死**：`pid` 存在时不论子进程状态（已退出 / 仍在运行 / `run_argv` 中途抛错）一律**主动 `killpg(SIGKILL)` 整组 + `waitid(WNOWAIT)` 窗口扫残留 + `waitpid` 回收 leader**，总预算 ≤2 s；**不允许只等待/回收已退出进程而留下仍在运行的测试进程**；`cleanup_incomplete` 时临时目录不删并登记重试。PLAN §6 同步。
- **P2 #44 区分两条异常路径**：#44 明确验证「异常真正逃出 `run_argv()`（`res is None`，monkeypatch 让它 raise）」，另以「返回 `internal_error` 结果」分支作对照，两条分别断言。
- **新增 M0 #45**：异常时子进程仍在运行（测试 `sleep 60` 再起子进程）→ 必须整组 SIGKILL、≤2 s、无同组存活与后台孤儿、临时目录不删并登记；归 B 类，与 #42/#44 同为 **M2 发布硬前置**。M0 清单 45 项，设计草稿完成判定计数与归类同步。
- 版本号同步 v1.11（PLAN / 设计草稿 / README）。


## 21. v1.12 评审修订记录

- **P1 PGID 复用竞态闭环**：新增硬性不变量「**只有 `safe_reap()` 回收 leader**」——`run_argv()` 禁用 `Popen.wait/poll/communicate`、`os.waitpid`，只能用 `os.waitid(P_PID, … WEXITED|WNOHANG|WNOWAIT)` 探测退出；因此进入 `safe_reap()` 时 leader 要么在跑、要么是未回收 zombie，PID/PGID 仍被占用，首次 `killpg` 前 PGID 不可能被复用。平台无 `waitid` → `platform_unsupported`，**不得**退回「先 wait 再 killpg」，并加静态扫描验收。
- **P1 #45 验收边界**：硬要求收窄为「**原进程组内** 2 s 无存活」，`setsid()` 逃逸后代写明**不在保证范围**（验收不构造逃逸进程、不宣称全进程树清理）；PLAN §6 与 §9 同步。
- **P2 新增 M0 #46**：覆盖「leader 已退出未回收（zombie）+ 同组子进程仍存活」的 `WNOWAIT` 保护场景——`run_argv` 不回收 leader → `safe_reap` 观察到退出不减员 → 扫并 `killpg` 同组残留 → `waitpid` 回收；≤2 s、无残留；用无关「哨兵进程组」验证未被误杀。M0 清单 45 → **46 项**，归 B 类、M2 发布硬前置。
- 版本号同步 v1.12（PLAN / 设计草稿 / README）。


## 22. v1.13 评审修订记录

- **P1-1 清理顺序统一**：设计草稿把 POSIX 分支与 `safe_reap` 说明合并为**唯一规范清理顺序**——① `pid is None` 直接返回；② `killpg(pgid, SIGKILL)`；③ 循环 `waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 观察退出（不回收）+ `killpg(pgid, 0)` 复查/再杀同组残留（≤2 s）；④ 最后 `waitpid` 回收 leader；⑤ **回收之后绝不再 `killpg`**；⑥ 预算用尽/异常 → `incomplete=True`。删除「无 WNOWAIT 退回 best-effort」的冲突句，统一为「无 `waitid` → `platform_unsupported`」。PLAN §6 同步。
- **P1-2 Popen 生命周期纳入不变量**：`RunHandle` **强引用 `popen` 对象直到 `safe_reap` 完成**（防 `Popen.__del__` 加入 `subprocess._active` 后被其他 `Popen` 的 `_cleanup()` 间接 `waitpid`）；回收后回填 `proc.returncode`；若 M0 实测仍提前回收 → 改用 `os.posix_spawn`/`os.fork` 不经 `Popen`。
- **P2-1 #46 观测口径**：逐步断言——进入 `safe_reap` 前 `waitid(WNOWAIT)` 可观察退出且 `/proc/<pid>/stat` 为 `Z`；spy 记录实际调用顺序；哨兵进程组全程存活；leader 由 `safe_reap` 的 `waitpid` 回收；同组子进程消失；≤2 s。
- **新增 M0 #47（Popen 生命周期）**：隔离实跑 + GC/多 `Popen` 压测 + 进程状态观测；归 B 类、M2 发布硬前置。M0 清单 46 → **47 项**。
- 版本号同步 v1.13（PLAN / 设计草稿 / README）。


## 23. v1.14 评审修订记录

- **P1-1 `killpg(pgid, 0)` 清空判据错误**：未回收的 zombie leader 让 `killpg(pgid, 0)` 恒返回成功，清理循环会在预算内空转。改为：循环用 `waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 观察 leader + **非 zombie 成员探测**（Linux `/proc/[0-9]*/stat` 的 `pgrp==pgid && state!="Z"`；macOS `ps -o pid,stat -g <pgid>`；探测不可用退化为「SIGKILL 后 ≤300 ms 宽限期」并记 `member_probe=unsupported`，不算 `incomplete`）；循环满足「leader 已退出 且 无非 zombie 成员（或宽限期已过）」后才 `waitpid` 回收 leader；预算到点仍有非 zombie 成员 → `incomplete=True`（仍回收 leader，避免僵尸泄漏）。**`killpg(pgid, 0)` 只可作旁证，不得作退出条件**。
- **P1-2 PLAN §6 旧表述**：删除「不可用平台退回 best-effort 并在诊断标注」，与 `platform_unsupported` 规则统一。
- **P2-1 #46 平台分支**：`waitid(WNOWAIT)` 为跨平台主判据；Linux 用 `/proc/<pid>/stat`，macOS 用 `ps -o stat= -p <pid>`（无 `/proc`，不把 Linux 断言当 macOS 判据）；测试自身也不得用 `killpg(pgid, 0)` 判空。
- **P2-2 #47 观测口径**：主判据改为 `waitid(WNOWAIT)` 仍可观察 + `proc.returncode is None`；`subprocess._cleanup()` 走 `_internal_poll()`，不把「spy `poll()`」当证据（可 spy `_internal_poll`/`_try_wait` 辅助）。
- **新增 M0 #48**：验证 zombie leader 下 `killpg(pgid, 0)` 仍成功（确认不可用）与新清空判据能在预算内完成；归 B 类、M2 发布硬前置。M0 清单 47 → **48 项**。
- 版本号同步 v1.14（PLAN / 设计草稿 / README）。


## 24. v1.15 评审修订记录

- **P1-1 探测不可用不再算完成**：删除「宽限期后不算 incomplete」路径。非 zombie 成员探测能力（Linux `/proc` 可读可解析；macOS `ps`/libproc 可用）与 `waitid`、`killpg` 一起作为**启动前平台前置检查**，任一缺失 → `platform_unsupported`、不启动子进程；运行中探测异常 → `incomplete=True(reason="member_probe_error")`，不当作清空。
- **P1-2 `waitpid(WNOHANG)` 返回 0 的语义**：明确「已回收 (`reaped`)」与「已发信号但未回收」严格区分——预算到点或 leader 仍存活时 `waitpid(WNOHANG)` 可返回 0 → `leader_unreaped=True`、`incomplete=True`，登记到进程内「待回收 leader 列表」，在下次验证结束与 `on_cleanup`/`on_unload` 用 `WNOHANG` 重试（永不阻塞）；`leader_unreaped` 时临时目录不删并登记，正常退出不判 `pass`（→ `not_run(cleanup_incomplete)`），超时保留 `timeout(cleanup_incomplete=True)`。
- **P2-1 `/proc/<pid>/stat` 解析**：按**最后一个 `')'`** 之后取 `state`/`pgrp`（`comm` 可含空格与右括号）；单文件 `PermissionError`/`ENOENT`（刚退出）跳过不误判为「有成员」；新增 M0 #49 合成样本单测。
- **P2-2 #48 拆分两条分支**：(a) 探测可用且为空 → 预算内完成、`waitpid` 回收、`incomplete=False`；(b) 探测不可用 → 平台前置检查 `platform_unsupported`、不启动（**不得出现宽限期后算完成**）；另测运行中探测异常 → `incomplete(member_probe_error)`。
- M0 清单 48 → **49 项**（#49 归 B 类、M2 发布硬前置）；版本号同步 v1.15。


## 25. v1.16 评审修订记录

- **P1-1 `/proc` 权限异常造成假清空**：`ENOENT`（进程刚退出）仍跳过；**`PermissionError`/内容无法解析**改判「**探测不确定**」——无法判断该 PID 是否属于目标组，**不得跳过当作「无成员」**；循环内重试/再探测，到预算仍不确定 → `incomplete=True`；M0 #49 验收同步（含权限模拟）。
- **P1-2 待回收 leader 的最终回收保证**：`leader_unreaped` 时除下次验证结束与 `on_cleanup`/`on_unload` 的一次性重试外，新增**有界后台回收线程**（daemon 单例，每 200 ms `waitpid(pid, WNOHANG)`，最长 60 s，最多同时跟踪 4 个；`on_unload` 置停并 `join(≤1 s)`）。**保证写实**：有界重试 ≤60 s + 卸载一次尝试；超过 60 s 仍未退出 → 放弃并记 `leader_reap_abandoned`（此时才可能遗留 zombie，属已知边界；永不阻塞钩子、永不无限运行线程）。新增 M0 #50。
- M0 清单 49 → **50 项**（#50 归 B 类、M2 发布硬前置）；版本号同步 v1.16。


## 26. v1.17 评审修订记录

- **P1-1 提前卸载的回收保证写准确**：明确「最终回收只在**插件进程存活期间**有保证」；`on_unload`/`on_cleanup` 停止线程前先做最后一次 `try_reap()`（≤1 s 有界），仍有 `pending` 记录 → 记 `leader_reap_on_unload_unresolved`（带 pid/pgid，诊断可见），此后 leader 退出可能在宿主进程存活期间留 zombie——**属已知边界，不再只说「超过 60 s 才可能遗留」**；文档/README 如实写明需重启宿主进程由内核清理。M0 #50(b) 专测该场景。
- **P1-2 并发回收协调**：待回收 leader 改为 `LeaderRecord{pid,pgid,state: pending|reaped|lost|abandoned,reason}`；**所有入口（后台线程、验证结束、`on_cleanup`/`on_unload`）只走唯一 `try_reap(rec)`**，全局 `threading.Lock`：状态非 `pending` 直接返回（幂等）；`waitpid(WNOHANG)` 返回 pid → `reaped`；返回 0 → 保持 pending；`ChildProcessError(ECHILD)` → `lost(reaped_elsewhere)`（不算失败、不计 zombie）；其他异常 → pending+诊断。M0 #50(c) 并发压测。
- **P2-1 容量上限语义**：上限 4 超限 → 新记录 `tracking=deferred`（不丢弃、不标 reaped），槽位空出后 FIFO 接上；60 s 无位 → `abandoned(capacity)` 并记日志；M0 #50(d)。
- **P2-2 #50 扩为 5 个独立场景**：(a) 延迟退出被线程回收；(b) 提前卸载后 leader 才退出（记录边界）；(c) 并发 `try_reap` 幂等；(d) 容量耗尽；(e) `on_unload` ≤1 s 停止、60 s 放弃、各记录最终状态可查。
- 版本号同步 v1.17。


## 27. v1.18 评审修订记录（M0 #1/#2 通过后）

- **M0 #1/#2 通过**（见 `docs/m0/REPORT-02-PREVERIFY.md`）：触发门控/顺序、同步阻塞与超时 fail-open、payload（含新观察字段 `telemetry_schema_version`）、`attempt` 从 0 起与宿主上限 3 均已实测；真实模型回合未验证（U-01 保留）。
- **F-04（设计决策）`coding` 不再是门控**：激活仍严格按 §5 项目归属铁律（会话→项目→主目录）；Hermes 的 `coding` 标志降为**参考信号**，只记入诊断，不再出现在 `skipped` 条件中；是否自动验证由「项目已激活 + `autotest_enabled` + 配置了命令 + 轮数未耗尽」决定。`agent.coding_context: on` 仅作为用户可选的提示，不是插件正常工作的前提。同步删改 §6 状态区分与 §9 验收。
- **F-05（硬约束）钩子超时不等于回调被终止**：宿主超时只放弃等待（fail-open、不 join、不取消），被放弃的回调线程可能继续运行；插件不得依赖宿主超时清理子进程——子进程生命周期只由插件自己的 `deadline = min(timeout_seconds, hook_callback_timeout − 5 s)`（从配置读 `hook_callback_timeout`）与 `safe_reap` 管理；**项目单飞锁覆盖整个回调（含执行与清理）**，上一次被放弃的回调仍在跑时下一次回调 `not_run(busy)`；写入 §6 硬约束与 §9 验收。
- 版本号同步 v1.18（PLAN / 设计草稿 / README）；本轮未开展 #12/#13、未做真实模型回合、未写实现代码。


## 28. v1.19 修订记录（F-05 设计缺口补齐 + M0 #12 通过）

- **F-05 缺口一（锁归属/释放）**：明确**项目单飞锁由 M3 `closer` 在 `on_pre_verify` 入口获取、`finally` 释放，覆盖整个回调**（命令解析 → M2 执行 → 子进程回收 → 临时目录处理）；M2 `verifier` 纯执行层不自己拿锁，改为接收 closer 传入的 `lease` 并断言其有效；若锁被上一次被放弃的回调持有，新回调直接 `not_run(busy)`。伪代码同步（`acquire_slot` 从 `execute_verification` 移到 `on_pre_verify`）。
- **F-05 缺口二（预算不足）**：`deadline = min(timeout_seconds, hook_callback_timeout − 5 s)`；**若 `hook_callback_timeout − 5 s ≤ 0` 或预算 ≤0 → 不启动子进程，`not_run(budget_insufficient)`**（新增 not_run 原因），不让 0/负预算进入执行。
- **验收拆分**：F-05 拆为「正常预算：插件 deadline 先到并完成清理，宿主不超时」与「异常滞留：清理后仍滞留 → 锁不提前释放、下次 `not_run(busy)`」两场景，另加 `hook_callback_timeout ≤ 5 s → budget_insufficient`。
- **M0 #12 通过**：`config_schema` 扁平 `a.b` 键在 `hermes plugins validate` 上「shape valid」；`dict` 等类型声明与别名（`string/integer/number/boolean/array/object/secret`）合法；未知类型/非 mapping/`required` 非布尔/`config_schema` 为 list/JSON-Schema 嵌套写法均被拒且报错可定位；**实测发现**：扁平点号 schema 键与嵌套 settings 互相不匹配（`ctx.get_config` 只读嵌套、`validate_config_schema` 只按字面键查），详见 `docs/m0/REPORT-03-CONFIG-SCHEMA.md`（→ F-06 设计决策：v0.1 配置键改单段或分组 dict）。


## 29. v1.20 评审修订记录（F-06 落实 + M0 #12 通过）

- **F-06 采纳方案 1：配置键全部改单段名**（PLAN §7/§8、DESIGN §7、README 同步）：`workflow_enabled`、`workflow_level`、`autotest_enabled`、`autotest_commands`（仍是 dict 值，键 `project_id`/`slug`/主目录路径 → argv 列表；不是嵌套插件配置）、`autotest_timeout_seconds`、`autotest_max_repair_rounds`、`advisor_enabled`。`config_schema` 按单段键声明（示例见 DESIGN §7）。
- 明确三条限制并保留：**`choices` 只是 UI 下拉不是校验**；**`secret` 只按 `str` 校验**（非秘密保护）；**`hermes plugins validate` 的 shape valid 只证明清单形状，不等于用户配置值通过**（加载期仅 warning 不阻断，插件自校验）。
- **M0 #12：通过**（F-06 作为其发现 → 已按评审裁决落实）；#1/#2 记为「通过（非端到端，U-01 保留）」；F-05 设计修订通过、运行时待验证。
- 本轮只落实文档；未开 #13 之前不启动新实验。


## 30. v1.21 修订记录（#13 通过 + F-07/F-08/U-03 状态更正）

- **M0 #13 通过**（`docs/m0/REPORT-04-INSTALL-UNINSTALL.md`）：install→enable→doctor→validate→disable→remove 实测；唯一残留 `cache/plugin-update-locks/<id>.lock`。
- **F-07（验收口径）**：卸载保证不含 Hermes 宿主锁文件——`cache/plugin-update-locks/<plugin>.lock` 由宿主 `plugin_update_lock()`（`plugins_auto_update.py:35-54`，`_file_lock`）创建/管理，供多进程更新互斥，卸载不删、后续更新复用；插件不删它；验收只记录路径与性质，**不宣称 Hermes 文件系统零残留**。（源码只读确认；「后续更新是否清理复用」以同函数每次更新重新进入为准，未实跑更新流程。）
- **F-08（运维条件）**：`enable` 会触发依赖同步并可能下载默认插件（实测 ~78 s + 4 个默认插件；无代理时依赖下载 `tls handshake eof` 失败）；归为 Hermes 已知运维条件，验收区分「插件自身 install/enable / 首次默认插件安装 / 依赖同步」三件事。
- **U-03 措辞更正**：本轮无运行中 gateway，**只证明无 gateway 时 POSIX 的 disable/remove 可成功**；运行中 gateway 时是否需先停、是否拒绝 remove、`--force`、是否触发 `on_unload`、旧模块是否驻留，**均未验证（保留 U-03）**；Windows pending-delete 同样未实跑。运行中 gateway 的行为以 M0 #22 为准，待授权实测。
- `/home` 误建 14 项已按用户批准的可枚举清单定向删除（保留 `/home/bobvane`、`/home/yjuan`）；清理后 `/home` 仅余这两项。
- 版本号同步 v1.21（PLAN / DESIGN / README）。


## 31. v1.22 评审修订记录（M0 #22 通过 + --no-deps 语义澄清）

- **`--no-deps` 语义澄清**（评审问题）：`--no-deps` 仅跳过插件自身依赖同意/安装（并保持未启用），**不跳过 Hermes 自身 pm-runtime/source-update 依赖同步**；实测带 `--no-deps` 仍下载 `hermes-pm-runtime` 的 `tomli-w`（无代理 `tls handshake eof`，代理成功）。§6 F-08、REPORT-04 已更正。
- **M0 #22 通过**（`docs/m0/REPORT-05-GATEWAY-REMOVE.md`，临时 HERMES_HOME 内真实 `gateway run`，无平台；真实 gateway 未触碰）：
  - **「gateway 运行中拒绝 remove」的真实条件**：仅当存在 `<HERMES_HOME>/profiles_run_elsewhere/<profile>.json` 且其 `plugin` 命中该插件名（`hermes_cli/plugins_cmd.py:136-150` `_refuse_while_running_profiles`、`profiles_run_elsewhere.py`）：`remove`/`disable` 均 **rc=1 拒绝**、插件与配置不变，报错 `Cannot remove plugin 'm0-gw' while it is running profile 'work' elsewhere… pass --force`；`--force` → rc=0 删除成功，**marker 文件保留不删**。单纯 gateway 正在运行/已加载插件**不会**拒绝 remove。
  - **运行中 gateway 无 marker 时**：`remove` 成功（rc 0，目录/元数据/配置清除），gateway 仍存活，**`on_unload` 未在 remove 时触发**（旧模块驻留网关进程）；显式 `reload-plugins` 后网关内 `on_unload` 触发、插件列表不再含该插件。**`disable` 会触发网关 reload 并执行 `on_unload`**（输出「The running gateway reloaded its plugins and unloaded m0-gw; platform hooks it already wired up stay until a gateway restart」）；`enable` 触发 reload 并重新 `register`（同网关 pid）。
  - 结论/设计影响：卸载清理承诺中 `on_unload` 在 `remove` 时**不保证**在运行中 gateway 上立即触发（需随后 reload/restart）；验收 #9 的 `on_unload` 行为按「disable → 触发；remove → 需 reload/restart」记录。
- **文档一致性**：README 两处「已知边界」合并为一节；PLAN §12 补 F-07 宿主更新锁与 #22 结论；REPORT-04 的 R-21 与 F-08 措辞更正并标注清理已批准完成。
- 版本同步 v1.22（PLAN / DESIGN / README）。

## 32. v1.23 评审修订记录（卸载保证时间点统一）

- **PLAN §3 卸载口径改为两阶段**：T0 磁盘卸载（remove rc=0：目录/元数据/配置消失，但运行中 gateway 的旧模块与 `on_unload` 尚未处理）→ T1 运行时卸载完成（`disable` 触发的 reload / 显式 `reload-plugins` / gateway 重启 → `on_unload` 执行、自有线程/子进程清理）；**零残留判定时点为 T1；不承诺 remove 返回即运行时零残留**。T0→T1 间插件仍有界（回收线程 ≤60 s，最迟 `on_unload` 停止）。PLAN §12、README、DESIGN §1 同步；验收/报告在 T1 检查。
- **措辞收紧**：`--force` 保留 marker 的后续 profile 影响维持「源码推断、未实测」；无 messaging platform 的 gateway 实验不用于宣称平台适配器 live 行为（U-03 残余保留）；Windows pending-delete 仍未验证。
- **运行环境纪律**：临时 `HERMES_HOME` 不等于 OS 隔离；后续实验在 NAS 生产环境上只对明确目标做删除/终止/重启（逐项列出路径或 PID，不用可能扩大范围的通配/递归目标），不触碰真实 gateway、系统目录与配置。
- 版本同步 v1.23（PLAN / DESIGN / README）。

## 35. v1.26 修订记录（T1 独立证据要求）

- **T1 独立证据细则**：防 PID 复用须比对原进程身份——`pid` + `/proc/<pid>/stat` 第 22 字段 `starttime`（可加 `pgid`；`starttime` 在 Popen 成功后记录），不一致即视为原进程已消失；并须扫描整个进程组（`pgrp == 原 pgid` 且非 zombie 的成员）确认无残留，不得只查 leader 就推断全组干净。PLAN §3、DESIGN §1、README 同步；版本 v1.26。

## 34. v1.25 修订记录（abandoned 不计零残留）

- **T1 判定补充**：`abandoned(capacity|timeout)` 只是放弃跟踪，**不证明 leader 已回收**；T1 查到 `abandoned` 须另有独立证据（`/proc/<pid>` 不存在或 `waitid` 无该子进程等）才可判零残留，否则记为未解决的回收问题。仅 `reaped` 与 `lost(ECHILD)` 可视为已回收/无 zombie。PLAN §3、DESIGN §1、README 同步；版本 v1.25。

## 33. v1.24 修订记录（T1 零残留判定细则）

- **PLAN §3 T1 补充**：T1 零残留不能只凭 `on_unload` 被调用认定——须核对线程/子进程已停止并回收、待回收 leader 的最终状态（`reaped`/`lost`/`abandoned`）；若 `on_unload` 时仍有 `pending` leader → `leader_reap_on_unload_unresolved`（已知边界，宿主进程存活期间可能遗留 zombie），不得计入运行时零残留或宣称回收完成。DESIGN §1 同步；版本 v1.24。
