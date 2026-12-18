# hermes-code-agent 开发计划（v0.4）

> 本文是项目的唯一基准文档：项目定位、已定原则、插件设计、开发路线与验收标准。实现代码另起提交。

## 0. 定位

一个**纯插件**，把 Hermes 已有的编程能力（`/plan`、checkpoints、auto-lint、`hermes verify`、AGENTS.md 分层注入、`delegate_task`）**串成默认工作流**——补的是「默认值与流程」，不是「引擎」。

**为什么是这一层**：同一个模型在 Claude Code 里编程更强，差异在外壳（harness）的五个机制——① 项目约定每轮注入上下文；② 编辑后 lint/测试结果自动回灌、当场自修；③ 测试/git/搜索的工具授权不打断工作链；④ 自动压缩与续做保住长任务；⑤ 子代理并行做探索/审查。Hermes 的 ①③④⑤ 以及 lint 反馈、验证执行器、checkpoints、hook 系统**都已经有**，多数只是默认关闭或没串起来。本插件做三件事：**接线**（把已有机制串成默认流程）、**体检**（只读检查默认值并给出建议命令，不代改）、**规则集**（捆绑技能里的编码纪律）。

**与 Hermes 内置 `verify_on_stop` / `verify_guidance` 的关系**：Hermes 已有一个「证据台账」（`agent/verification_evidence.py`）被动记录模型是否在改动后跑过验证命令，并在收尾时提醒模型去跑；但**它从不自己跑测试**。本插件的增量是：编辑后在后台**自动跑**测试、失败自动回灌、无需模型多花一轮去「决定要不要跑」。这个增量是否值得，由 §10 的效果评估来回答（不达标就只发布体检 + 规则集）。

## 1. 硬约束（不可违反）

来自项目所有者的两条硬要求：

1. **以 Claude Code（及其他靠前开源客户端）的规矩为蓝本**。
2. **绝不修改 Hermes 核心**。插件必须可装、可卸，卸载后 Hermes 与项目回到装之前的样子。

由此推出的工程纪律（写进代码评审清单与测试）：

- 依赖分三层，写清楚边界：
  - **(a) 公开插件接口**：`register(ctx)`、hook（`pre_llm_call` / `post_tool_call` / `pre_verify`，v0.2 才考虑 `pre_tool_call` / `transform_tool_result`）、`ctx.get_config` / `ctx.set_config`、`ctx.post_message`、`ctx.session_cwd()`、`ctx.register_skill`、`ctx.register_cli_command(name=..., help=..., setup_fn=..., handler_fn=...)`、`ctx.register_command(...)`（会话内斜杠命令）、`ctx.register_system_prompt_section`（可调用渲染函数，收到含 `session_id`/`conversation_id`/`cwd`/`profile_name`/`platform` 的只读会话信息映射）、`ctx.on_unload()`、`ctx.spawn_task()`。
  - **(b) 只读数据契约**：`persistence_assembly.open_persistence_reader`（白名单内）读会话行；`sqlite3` 只读打开 `$HERMES_HOME/projects.db`（唯一的非 API 只读耦合，见 §3）。
  - **(c) 禁止**：任何其他 Hermes 内部模块 import、任何 Hermes 源码/配置写入。
- **除白名单外零 import**：只 import `hermes_cli/data/plugin_api.json` 里列出的名字（如 `persistence_assembly`）；CI 里用 `plugin_api.json` 做静态契约校验。
- `plugin.yaml` 用 `config_keys` 声明本插件只读的 Hermes 核心配置键（`checkpoints`、`agent.max_verify_nudges` 等），让 `hermes config get` 认这些键（仍只读，不写）。
- **不写 Hermes 全局配置**（不调用 `hermes config set`，不改 `config.yaml`）；需要读全局值时走 `hermes config get <key>`（只读）。
- **零持久状态**：不使用 `ctx.state` / `plugin_data_dir()`（Hermes 的 `hermes plugins remove` 不会删除 `plugin-data/`，用了就会留下残留）。运行状态只在进程内存里；项目文档只放项目目录内。
- 失败即静默不激活（fail-closed），任何异常不得影响 Hermes 正常回合。
- 不在 `pre_tool_call` 里做任何 I/O：该钩子超时 **fail-closed**（超时会阻断全部工具调用，`hermes_cli/plugins_dispatch.py`）。

## 2. 对标：Claude Code 规矩 → 本插件落地

| Claude Code 机制 | 本插件怎么做 |
|---|---|
| CLAUDE.md 每轮自动进上下文 | 不重造：Hermes 已有 AGENTS.md 分层注入；工作流规矩写进项目 `AGENTS.md` + 捆绑技能 |
| Plan Mode（先计划再动手） | 沿用 Hermes 内置 `/plan`（纪律级，非封锁）＋规则集约束；v0.1 不做工具封锁 |
| Stop hook 强制验证 | `pre_verify` 钩子：本轮编辑过代码且未验证时，报告后台测试结果，失败返回 `{"action":"continue","message":...}` 回灌给模型自修（见 §6.2） |
| 编辑后自动 lint | Hermes 已内置默认开启，不重复做 |
| 检查点 / `/rewind` | **只检测、只提示**（见 §6.3），不代用户改配置 |
| 架构/设计/roadmap 文档关键节点更新 + 人批准 diff | 捆绑技能 + 规则，不自动重写 |
| 探索/审查子代理并行 | 规则集约定用 Hermes 的 `delegate_task`（已有） |
| 权限/信任（hooks 与项目命令需确认） | 自动执行的测试命令**必须由用户显式配置**；自动探测的命令只作建议，不默认执行（见 §6.2 信任模型） |

## 2.1 已定原则（项目级，不再逐次讨论）

- **生效铁律**：只对「已归属 Hermes 项目 + 项目已设目录」的会话生效；无项目归属的会话完全不激活。装了插件的项目全局生效，不做逐项目询问。
- **文档位置**：项目文档全部放项目目录内（`docs/` 为主；机器状态/缓存进 `.hermes/`），不污染 Hermes 系统；用户弃坑时删项目目录即可全清。
- **文档维护契约**：架构/设计/roadmap 在关键节点更新、diff 经用户批准；日常小知识走 Hermes memory 自动捕获。
- **checkpoints**：属于 Hermes 全局设置，插件**只检测并提示**，不代用户开启（见 §6.3）。
- **对标对象**：Claude Code 为主，兼顾 Codex CLI、Gemini CLI、Aider、OpenCode、Cline/Roo Code。

## 3. 生效判定（生效铁律的实现）

- 链：**会话 → 项目（`sessions.project_id`）→ 项目 primary folder（`projects.projects.primary_path`）**。
- `project_id` 为空、项目不存在/已归档、primary folder 为空或路径不存在 → **完全不激活**（所有 hook 直接返回）。
- 读取方式（全部只读，不写、不建库、不迁移）：
  - **会话 → `project_id`**：公开白名单里的 `persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(session_id).as_session_row()["project_id"]`（官方 `hermes_state` 弃用表的替代路径；不用已弃用、将于 v0.27 移除的 `hermes_state.SessionDB`）。
  - **`project_id` → `primary_path`**：没有公开 API（`hermes_cli.projects_db` 不在 `plugin_api.json` 白名单）→ 用标准库 `sqlite3` **只读**（`mode=ro`）打开 `$HERMES_HOME/projects.db`，查 `SELECT primary_path FROM projects WHERE id=? AND archived=0`（与核心 `active_project_primary_path()` 的查询一致；核心本身也只认 `projects.primary_path`，不回退 `project_folders`），并校验路径 `resolve()` 后存在且是目录（符号链接按解析后的真实路径判断）。这是本插件**唯一**的数据层只读耦合点。
  - 本机 v1.0.5 已核实：`state.db.sessions` 有 `project_id` 列且当前会话确有值；`projects.db` 有 `archived` 列与 `projects.primary_path`。其他版本若缺列 → 未激活（fail-closed）。
  - 耦合治理：查询前用 `PRAGMA table_info` 做列探测、`PRAGMA user_version` 做版本探测；`plugin.yaml` 声明已测试的 Hermes 版本范围；CI 用真实 `projects.db` 做 schema 契约测试；不提供目录白名单逃生口（会弱化生效铁律）。
  - 任一步失败、列缺失、项目归档、路径不存在 → 视为未激活并记 debug 日志（fail-closed）。
  - 不采纳「用 `session.cwd` 或 git 根目录落在项目目录内即激活」的替代方案：那会改变生效铁律（无项目归属的会话必须完全不激活）。
- **缓存**：判定结果按 `session_id` 在内存缓存（TTL 60 s），不在每个 hook 里都读库；`pre_llm_call` 等每轮钩子只用缓存。

## 4. 目录结构

```
hermes-code-agent/                  # 仓库根（= 插件源码，可整目录安装）
├── plugin.yaml                     # 清单：name/version/description/provides_hooks/config_schema
├── __init__.py                     # register(ctx)：注册 hook / skill / CLI
├── activation.py                   # 生效判定（会话→项目→目录）+ 缓存
├── workflow.py                     # 纪律注入（system prompt section + pre_llm_call）
├── autotest.py                     # 后台测试（编辑记账、防抖、单飞、子进程、缓存、回灌通道）
├── advisor.py                      # 配置体检（只读检测 + 建议命令）
├── cli.py                          # `hermes code-agent status` 诊断命令
├── skill/SKILL.md                  # 捆绑技能：规则集（围栏/小错误审计/测试流程/文档规范）
├── tests/                          # 单测：用临时 HERMES_HOME 走真实发现路径
├── docs/PLAN.md                    # 本文件
└── README.md
```

说明：插件代码与项目文档同处一个仓库；Hermes 安装插件按目录拷贝，`docs/` 不影响加载。

## 5. 配置字段（`plugin.yaml` 的 `config_schema`，落在 `plugins.entries.hermes-code-agent.settings`）

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `workflow.enabled` | bool | `true` | 是否注入工作流纪律 |
| `workflow.level` | str（`remind` / `strict` / `off`） | `remind` | `remind`=每轮提醒规则；`strict`=额外要求先给计划再改代码（仍是纪律，不封锁） |
| `autotest.enabled` | bool | `true` | 编辑后是否后台自动跑测试 |
| `autotest.command` | str | `""` | **显式配置的测试命令**（如 `pytest -q`）。留空 = 不自动执行任何命令，只在 `status` 里给出探测到的建议命令 |
| `autotest.allow_detected_command` | bool | `false` | 允许自动执行 `hermes verify --detect-only` 探测出的命令（默认关；见信任模型） |
| `autotest.fast_command` | str | `""` | 相关测试优先（如 `pytest -q {{paths}}`，`{{paths}}` 替换为本轮改动文件）；空则用 `command` |
| `autotest.timeout_seconds` | int | `120` | 单次后台测试超时（超时杀进程组，按失败回灌） |
| `autotest.debounce_seconds` | int | `2` | 连续编辑的防抖等待，合并为一次测试 |
| `autotest.pre_verify_wait_seconds` | int | `3` | `pre_verify` 等待正在跑的测试的最长时间（≤ 3 s；超时即放行，不拖尾延迟） |
| `autotest.executor` | str（`subprocess` / `terminal_tool`） | `subprocess` | 执行方式：`subprocess`=插件自起子进程（只跑显式配置的命令）；`terminal_tool`=经 `ctx.dispatch_tool("terminal")` 走宿主审批/凭据/脱敏管线（需 M0 实测可行性） |
| `autotest.max_repair_rounds` | int | `2` | 允许模型「修复后再验证」的最大轮数（**同时受** `agent.max_verify_nudges`（默认 3）与 `pre_verify` 的 `attempt` 约束）。设 2 是为了失败 → 修复 → 再验证一次能通过；不是「总共只回灌 1 次」 |
| `docs_contract.enabled` | bool | `true` | 规则集里的文档契约是否启用 |
| `advisor.enabled` | bool | `true` | 配置体检（`status` 里列出建议项与可复制命令） |

## 6. 模块设计

### 6.1 纪律注入（workflow.py）

- `ctx.register_system_prompt_section("hermes-code-agent", render_fn)`：新增会话冻结写入系统提示（不破 prompt cache）。**已知限制**：系统提示段每会话冻结一次，若会话在创建后才归属项目，纪律段本次不会出现；此时仍由 `pre_llm_call` 的每轮注入兜底。
- `pre_llm_call`：仅激活项目追加简短上下文（返回 `{"context": ...}`，注入本轮 user message，cache 安全）。用途：① 纪律一行；② 若有「上一轮改动后自动测试失败、尚未告知」的报告，则在这里回灌摘要（见 §6.2 第二通道）。
- 内容全部来自捆绑技能的规则集（单一来源），避免提示词两处漂移。

### 6.2 auto-test（autotest.py）

设计要点：`pre_verify` 是**超时有界**钩子（默认 30 s，超时 worker 被丢弃、fail-open），所以绝不在其中同步跑测试；测试在后台跑，`pre_verify` 只读内存缓存。

**信任模型（安全）**
- 只有用户**显式配置**的 `autotest.command` 会被执行；自动探测（`hermes verify --detect-only --json` 的 `test` 命令）默认只在 `status`/提示里展示为建议，除非用户打开 `autotest.allow_detected_command`。避免「打开不可信仓库就自动执行项目里的命令」。
- 子进程使用**最小环境变量白名单**（`PATH`、`HOME`、`LANG`、`TMPDIR`、`PYTHONPATH`/`VIRTUAL_ENV` 等必要项），剥离 `*_API_KEY`、`*_TOKEN`、`*_SECRET` 等。
- 只在 Hermes `terminal.backend` 为 `local` 时运行（`hermes config get terminal.backend`，缓存）；否则 `not_run`（宿主机子进程与 docker/ssh 后端环境不一致，结果不可信）。
- README 写明威胁模型：插件只跑用户配置的命令、只读访问本地数据库、不写全局配置。

**改动记账与触发**
- 权威的改动集合取自 `pre_verify` 的 `changed_paths`（Hermes 自己记录的 `_turn_file_mutation_paths`）。`post_tool_call` 只用来**提前调度**：观察到 `write_file`/`patch` 成功即置脏（不自己维护改动路径，避免 `execute_code`、`sed -i`、`git checkout` 等漏记/多记）。
- 模型自己用 `terminal` 跑测试命令时：**取消**正在跑的后台任务，并按退出码记账——**退出码 0 才记为 `pass`（已验证）**，非 0 记为 `fail` 并刷新缓存；`--help`/`--version`/`--list` 等不算测试。
- 改动路径里出现敏感文件（`.env`、`*.pem`、`*.key`、`id_rsa*`、凭据目录）时：不记入摘要/状态文本，只保留文件名。
- **代际与指纹**：每个项目单调递增 `generation`，每次改动 +1；测试任务启动时记下 `started_generation` 与代码指纹（`(project_id, resolved_cmd, sorted[(path, mtime_ns, size, 小文件内容摘要)])` 的哈希）。测试完成时若 `generation` 已变 → 结果标 `stale` 丢弃，不作为当前代码的证据；`pre_verify` 只有代际与指纹都一致才采信。
- 基线：每个会话首次运行结果存为基线；之后只回灌**新增**的失败（基线里已有的失败不报，或摘要注明「改动前已存在」）。

**后台测试任务**（进程内每项目单飞 + 防抖；跨进程不做保证）
- Python `subprocess` 在项目目录直接运行测试命令（**不经过 `terminal` 工具** → 不触发审批、不占工具回路）。`start_new_session=True`（POSIX）/ `creationflags=CREATE_NEW_PROCESS_GROUP`（Windows）；超时杀进程组。
- monorepo：`changed_paths` 落在哪个子项目（最近的 `pyproject.toml`/`package.json`/`go.mod` 等）就在哪个目录跑。
- 运行环境：子进程沿用 Hermes 进程的 `PATH` 与虚拟环境（`VIRTUAL_ENV`/`PYTHONPATH`），否则 pyenv/uv/nvm 下会假失败；`status` 打印 `resolved_cmd`、`cwd`、`PATH` 与 venv 探测结果，便于排查「为什么没跑起来」。
- 结果状态，**异常绝不算通过**：`pass` / `fail`（带子类型 `non_zero` / `timeout` / `spawn_error`，回灌消息按子类型给不同提示：启动失败先查环境，不要盲改业务代码）/ `running` / `stale`（代际已变）/ `not_run`（未配置或未允许的命令、非 local 后端、插件自身代码出错——后者只记日志）。
- 摘要在写入缓存前脱敏（`redact_sensitive_text` 若在白名单内可用，否则按常见模式：`token/secret/password/key=`、`Bearer …`、URL 内凭据）并截断（头 10 行 + 尾 30 行，≤4000 字符且 ≤ 输出字节上限），防止大量日志占内存。
- 生命周期：`ctx.on_unload()` 里取消计时器、终止所有子进程（进程组）、清空内存缓存；已知限制：运行中禁用插件时 Hermes 已注册的 hook 不一定立刻解除（官方说明），所以回调本身必须能容忍被卸载后的状态。
- 内存有界：所有缓存（激活判定、改动记账、测试结果、已提示集合）带 TTL + LRU 上限（如 256/64 条），长挂机不会缓慢涨内存。
- **身份键**：`post_tool_call` 的 payload 实测含 `session_id` / `conversation_id` / `turn_id` / `task_id`（`tools/calls.py` 的 `CallIds.hook_kwargs()`）；`pre_verify` 只带 `session_id`。所以用 `post_tool_call` 建立 `session_id → conversation_id` 映射，内部状态键用 `(profile_name, project_id, conversation_id, turn_id)`，压缩产生新 `session_id` 时仍能续上。

**两条回灌通道**
1. `pre_verify(session_id, coding, attempt, changed_paths, …)`（快路径、纯内存）：未激活/关闭/无改动/`attempt >= max_repair_rounds`/已有通过记录 → `None`；缓存命中 `fail` → `{"action":"continue","message":"自动测试未通过：…摘要…修好后重跑测试再结束。"}`；测试仍在跑 → 最多等 `pre_verify_wait_seconds`（默认 3 s），仍未完成且还有修复轮次 → 返回 `{"action":"continue","message":"自动测试仍在运行，先别结束，稍后确认结果。"}`（有界，受 `max_repair_rounds` 与宿主 `max_verify_nudges` 双重封顶），否则 `None`；`not_run`/`stale` → `None`。
   - `attempt` 从 0 起算（`turn_stop_gates.py` 里 `_pre_verify_nudges` 初值 0），要有测试钉死。
2. 失败发生在收尾之后时：置「待告知」，下一次 `pre_llm_call` 注入 `{"context": "上次改动后自动测试未通过：…"}`（`pre_llm_call` 每轮一次，所以落在下一轮，不是当轮）；`transform_tool_result` 是否能把提示贴进同轮的下一个工具结果，作为 M0 验证项。

- 备注：`pre_verify` 不带 turn/tool-call 身份字段，同一回调跨会话复用同一 worker 槽（最多 3 个遗留 worker 后被跳过）；因此回调必须短、可被跳过。多个插件注册 `pre_verify` 时先到先得（`plugins.py` `get_pre_verify_continue_message` 取第一个非空返回），消息要短、被覆盖也无害。

### 6.3 配置体检（advisor.py，替代原 checkpoints_hint）

- 两个诊断入口：`hermes code-agent status`（终端 CLI，看插件加载/配置/版本/环境）与 `/code-agent status`（会话内斜杠命令，`ctx.register_command`，能拿到当前 `session_id`，看激活状态/项目路径/测试状态）。
- `hermes code-agent status`：打印当前会话是否激活、命中哪个项目、primary folder、各开关值、显式测试命令 `resolved_cmd`、`cwd`、`PATH`/venv 探测结果、探测到的建议命令、最近一次 auto-test 结果与失败子类型；以及进程内观测指标 `last_activation_ms` / `last_pre_llm_ms` / `last_pre_verify_ms` / `worker_state`（idle/debouncing/running/stale_skipped）/ `last_error_code`。纯只读。
- 体检项（只读检测，给出「当前值 → 建议值 → 用户可复制的命令」，**不代改**）：
  - `checkpoints.enabled`（建议 `true`，回滚能力）
  - 审批/工具授权策略（对应机制 ③）
  - 自动压缩相关开关（对应机制 ④）
  - `agent.max_verify_nudges`
  - auto-lint 是否开启
- 激活项目首次进入时若 Profile 全局 `checkpoints.enabled=false`，通过 `ctx.post_message` 提示一次（每会话一次），文案：「检测到当前 Profile 的全局 checkpoints 配置未启用，请确认当前会话是否需要开启」（全局配置 ≠ 会话级 `--checkpoints` 的实际生效状态，措辞不能等同）。
- 读取全局配置的方式：`ctx.get_config()` 只访问插件自己的命名空间，不能读 Hermes 全局配置 → 用 `hermes config get checkpoints.enabled`（只读子进程）或只读解析当前 Profile 的 `config.yaml`，二者都缓存。

### 6.4 捆绑技能（skill/SKILL.md）

规则集（重建的核心资产）：防呆围栏、小错误审计、测试流程、目录架构与设计文档标准化、文档更新契约、用 `/plan`、用 `delegate_task` 探索隔离。由 `ctx.register_skill("hermes-code-agent", skill/SKILL.md)` 注册；系统提示段与规则提示都引用同一份内容。

`pre_tool_call` 在 v0.1 **不注册**（超时 fail-closed，误伤全局）；v0.1 的约束全部是「提示 + 收尾验证」级。

### 6.5 已知限制

- 系统提示段会话内冻结（见 §6.1）。
- `delegate_task` 子会话若没有 `project_id` 则不激活（fail-closed），子代理的编辑不会被本插件记账（M0 确认子会话归属策略）。
- 后台测试与模型继续编辑/模型自己跑测试会共用工作树；我们只做「模型跑测试即取消后台任务」这一层防护，不做工作树锁。
- Windows 需单独分支（进程组、信号）。

## 7. 验收标准

功能：
- [ ] 非项目会话 / 无 primary folder 的会话：所有 hook 零动作（有测试断言）。
- [ ] 激活会话：系统提示含纪律段；`workflow.level` 三档行为有测试。
- [ ] 编辑代码后收尾触发一次测试；失败产生一次 continue 消息；`attempt` 从 0 起算、达上限不再触发（差一错误测试）。
- [ ] 同一文件连续改两次：旧结果不被采信（`edit_seq`/键一致性测试）。
- [ ] `autotest.command` 为空时不执行任何探测命令，只在 `status` 显示建议。
- [ ] `autotest.fast_command` 的 `{{paths}}` 替换正确；超长输出截断；含特殊字符的命令健壮。
- [ ] 三态语义测试：测试进程非零退出/超时 → `fail` 并回灌（绝不当 `pass`）；无命令/非 local 后端/插件自身异常 → `not_run`，不提示、只记日志。
- [ ] 子进程环境变量过滤测试（无 `*_API_KEY`/`*_TOKEN`）。
- [ ] 插件异常故障注入测试：强制回调抛错，断言回合正常完成。
- [ ] 同项目多会话并发隔离测试。
- [ ] 捆绑技能注册成功，内容与系统提示段同源。
- [ ] `status` 输出字段齐全（含体检建议与可复制命令、`resolved_cmd`/`cwd`/`PATH`、观测指标）。
- [ ] 人工跑测试的记账：退出码 0 → `pass`，非 0 → `fail` 并刷新缓存，`--help`/`--version` 不误判。
- [ ] 敏感文件（`.env`、`*.key`、`*.pem`）不出现在摘要/状态文本里。
- [ ] 缓存键含 `resolved_cmd` 与 `project_id`：改配置/改文件后旧结果不命中。
- [ ] 内存有界：LRU/TTL 上限测试。
- [ ] checkpoints 关闭时只提示一次、不写配置。

硬约束：
- [ ] `grep` 插件源码：除白名单外无 Hermes import；无 `hermes config set`；无写 `config.yaml`；无 `ctx.state`/`plugin_data_dir()`。
- [ ] `hermes plugins doctor` / `hermes plugins validate` 通过。
- [ ] 卸载验收：插件不产生任何自己的持久状态、不创建插件专属项目配置文件；卸载（或 `ctx.on_unload()`）时取消所有计时器、终止所有插件管理的后台任务与子进程；`hermes plugins remove hermes-code-agent` 后 Hermes 配置无改动、`$HERMES_HOME/plugin-data/` 下无本插件目录；测试框架自身产生的缓存（`.pytest_cache`、`__pycache__`、`.hermes/environment.json`）允许存在且插件不得删除它们。
- [ ] 代际测试：测试运行期间再次改文件 → 旧结果标 `stale` 不被采信。
- [ ] 修复闭环测试：失败 → continue → 修复后再次 `pre_verify` 能确认通过（`max_repair_rounds=2`）。
- [ ] 钩子耗时断言：无后台任务在跑时 `pre_verify` 回调 < 1 s；有任务在跑时 ≤ 15 s（预算内）。

## 8. 里程碑（每步可独立验收/发布）

- **M0 技术 spike（1～2 天）**：验证计划里的假设，产出一页「假设验证表」（见 §9）。
- **M1 `activation` + `status`（含体检）**：可独立验收、独立发布。
- **M2 `autotest`**（风险最大）：可单独灰度；命中率不达标则只发布 M1 + M3。
- **M3 `workflow` + 捆绑技能**。

v0.2（候选，均不改核心）：Plan 锁（`pre_tool_call` 返回 `approve` 级而非 `block`，配 TTL 与 `/code-agent unlock`）、围栏检查（纯内存 O(1)：先读后写、受保护路径、破坏性 git；禁止自动 `git reset --hard`）、收尾审查子代理（仅在改动文件数或 diff 超阈值时才建议 `delegate_task` 审查，避免每次都多一轮）、`transform_tool_result` 贴 lint 诊断（**最后做**：容易撑爆上下文、拉高成本，先 A/B 实测）。
v0.3+ 候选：repo-map（符号图，ctags/AST + 缓存 + 相关性裁剪）。
不做：沙箱后端、`/ship` 交付闭环、auto-review 代理、任何写 Hermes 配置或改核心的项。

## 9. M0 技术 spike 清单

| # | 假设 | 验证方式 | 不成立时的退路 |
|---|---|---|---|
| 1 | `pre_verify` 的 `attempt` 从 0 起算、payload 含 `changed_paths`/`coding` | 读 `turn_stop_gates.py` + 打日志实跑 | 调整 `max_attempts` 语义 |
| 2 | 收尾时后台测试能跑完（等待窗口命中率） | 2～3 个真实项目实测 | 依赖第二通道（`pre_llm_call`/`transform_tool_result`） |
| 3 | `pre_llm_call` 每轮只触发一次 | 实跑打日志 | 第二通道改 `transform_tool_result` |
| 4 | `persistence_assembly.open_persistence_reader` 可取到会话行与 `project_id` | 实跑 | 退回只读 sqlite 读 `state.db`（唯一耦合变为两个文件） |
| 5 | `hermes verify --detect-only` 无副作用 | 实跑对比目录 | 自己探测（读 manifest，不写） |
| 6 | `register_system_prompt_section` 的求值时机 | 读源码 + 实跑 | 明确为已知限制，只靠 `pre_llm_call` |
| 7 | `delegate_task` 子会话是否有 `project_id` | 实跑查库 | 明确不激活子会话 |
| 8 | `terminal.backend` 可通过 `hermes config get` 读取 | 实跑 | 读 `config.yaml` 只读（记录为耦合） |
| 9 | `ctx.post_message` 可用、首次进入激活项目的渲染与去重表现 | 实跑 | 改 `pre_llm_call` 注入提示 |
| 10 | 安装/卸载基线：`hermes plugins install` → `doctor`/`validate` → `remove` 后记录残留清单（`plugin-data`、`.hermes/`、测试副产物） | 实跑 | 更新 §7 验收口径 |
| 11 | 当前版本 Hermes 的 `plugin_api.json` 与 `config_schema` 校验规则（扁平键 `a.b` 是否被接受） | 读源码 + `hermes plugins validate` | 调整 §5 键名写法 |
| 12 | `ctx.dispatch_tool("terminal")` 从 hook 线程调用是否走审批、能否拿到退出码（`autotest.executor=terminal_tool` 可行性） | 实跑 | 只用 `subprocess` 模式 |
| 13 | `ctx.on_unload()` 在 `plugins remove`/disable 时是否触发、hook 是否立即解除 | 实跑 | 回调用卸载标志位自我保护 |
| 14 | `register_system_prompt_section` 的渲染函数收到的会话信息字段、以及每轮动态激活检查（`pre_llm_call`）在压缩后仍工作 | 读源码 + 实跑 | 明确限制并只靠 `pre_llm_call` |

## 10. 效果评估

- 自建 10～20 个小型编码任务（含故意引入的回归），对比装与不装插件：一次通过率、平均轮数、token 消耗、误报回灌率。
- 运行指标：回灌命中率（收尾时测试已完成并失败的比例）、回灌后修复成功率、`not_run` 占比。这是决定默认值（`workflow.level`、`autotest.enabled`）与是否保留 auto-test 的依据。

## 11. 风险与规避

- **Hermes 插件接口/内部漂移**：只用白名单 + 零其他 import；CI 跑 `hermes plugins doctor` / `hermes plugins validate`；读库/取接口全部 try/except 降级 no-op。上一版同名插件就死于内部 API 漂移。
- **hook 超时**：`pre_verify`、`post_tool_call` 等有界钩子默认 30 s fail-open、超时 worker 被丢弃（`plugins.hook_callback_timeout`）；`pre_tool_call` 超时 fail-closed 会阻断全部工具。→ 钩子里不做 I/O，测试在后台子进程跑。
- **等待窗口失配**：见 §6.2 两条通道 + §10 命中率指标；不达标就砍掉 auto-test。
- **自动执行项目命令**：见 §6.2 信任模型（显式配置才跑、最小环境变量、只 local 后端）。
- **`pre_verify` 尾延迟**：等待窗口默认 3 s（可配），超时即放行，不把回合尾延迟拉爆；等待期间状态标 `running`，由第二通道回灌。
- **测试环境误判**：子进程沿用 `PATH`/venv；`status` 暴露 `resolved_cmd`/`cwd`/`PATH` 供排查；启动失败（`spawn_error`）的提示先查环境而不是改业务代码。
- **多个 `pre_verify` 插件竞争**：先到先得，消息可能被覆盖；短消息，可被覆盖不致命。
- **卸载残留**：`hermes plugins remove` 不删 `plugin-data/` → 不写 `ctx.state` / `plugin_data_dir()`。
- **自动测试噪声**：Hermes 曾把 `verify_on_stop` 默认关掉（配置迁移注释：噪声 > 信号）→ 默认只跑一次、只看新增失败、摘要截断、防抖 + 单飞、可整项关闭。
- **基线失败**：见 §6.2 基线策略。
- **并发**：模型自己跑测试即取消后台任务；不做工作树锁。
- **数据层只读耦合**：`projects.db` 列/版本探测；变化 → 不激活；不影响 Hermes 正常运行。

## 12. 工程与 CI

- 仓库根即插件目录（`plugin.yaml` + `__init__.py` + 模块），`tests/`、`docs/` 不参与加载。
- `plugin.yaml` 用 manifest v2 字段声明兼容性：`manifest_version: 2`、`api_version: 1`、`requires_hermes`（已测试的最低版本）、`license`、`homepage`、`tags`。
- 测试用 `pytest`，全部用 `tmp_path` 构造隔离的 `HERMES_HOME` 与假项目目录，不碰真实用户库与全局配置。
- 契约测试（静态 AST 门禁，防回退）：扫描插件源码——除 `plugin_api.json` 白名单外禁止 Hermes import；禁止 `ctx.set_config`、`ctx.state`、`plugin_data_dir()`；禁止写 `config.yaml`；`sqlite3.connect` 必须带 `mode=ro`。
- 单元测试分模块：`test_activation.py`（A-01～A-05：无项目/归档/目录不存在/仅 cwd 不激活/schema 漂移 fail-closed）、`test_autotest.py`（三态、超时杀进程组、防抖单飞、脱敏截断、缓存键、`pre_verify` 快路径与 attempt 上限）、`test_workflow.py`（三档行为、单行提醒）、`test_cli.py`（status 字段）。
- CI（GitHub Actions）：`pytest`；能拿到目标版本 Hermes 的 `plugin_api.json` 时注入做白名单校验；可选 `hermes plugins validate` 冒烟（安装到临时 `HERMES_HOME` 后 validate，未装 hermes 时跳过）。
