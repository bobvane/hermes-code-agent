# hermes-code-agent 开发计划

> 状态：**调研阶段整合版（v1.0）**——已吸收多轮外部评审意见，尚未开始编码。
> 本文是项目唯一基准文档：定位、硬约束、插件设计、配置、验收、里程碑、风险。

## 1. 定位

一个**纯插件**，把 Hermes 已有的编程能力（`/plan`、checkpoints、auto-lint、`hermes verify`、AGENTS.md 分层注入、`delegate_task`）**串成默认工作流**——补的是「默认值与流程」，不是「引擎」。

**为什么是这一层**：同一个模型在 Claude Code 里编程更强，差异在外壳（harness）的五个机制——① 项目约定每轮注入上下文；② 编辑后 lint/测试结果自动回灌、当场自修；③ 测试/git/搜索的工具授权不打断工作链；④ 自动压缩与续做保住长任务；⑤ 子代理并行做探索/审查。Hermes 的 ①③④⑤ 以及 lint 反馈、验证执行器、checkpoints、hook 系统**都已经有**，多数只是默认关闭或没串起来。本插件做三件事：**接线**（把已有机制串成默认流程）、**体检**（只读检查默认值并给出建议命令，不代改）、**规则集**（捆绑技能里的编码纪律）。

**与 Hermes 内置 `verify_on_stop` / `verify_guidance` 的关系**：Hermes 已有「证据台账」（`agent/verification_evidence.py`）被动记录模型是否在改动后跑过验证命令，并在收尾时提醒模型去跑；但**它从不自己跑测试**。本插件的增量是：编辑后后台**自动跑**测试、失败自动回灌、无需模型多花一轮去「决定要不要跑」。这个增量是否值得，由 §10 效果评估回答（不达标就只发布体检 + 规则集）。

## 2. 硬约束与依赖边界

项目所有者的两条硬要求：

1. **以 Claude Code（及其他靠前开源客户端）的规矩为蓝本**。
2. **绝不修改 Hermes 核心**。插件可装、可卸，卸载后 Hermes 与项目回到装之前的样子。

依赖分三层，边界写死：

| 层 | 内容 | 规则 |
|---|---|---|
| (a) 公开插件接口 | `register(ctx)`；hook：`pre_llm_call` / `post_tool_call` / `pre_verify`（v0.2 才考虑 `pre_tool_call`、`transform_tool_result`）；`ctx.get_config` / `ctx.set_config`；`ctx.post_message`；`ctx.session_cwd()`；`ctx.dispatch_tool`；`ctx.register_skill`；`ctx.register_cli_command(name=, help=, setup_fn=, handler_fn=)`；`ctx.register_command`（会话内斜杠命令）；`ctx.register_system_prompt_section`（渲染函数收到含 `session_id`/`conversation_id`/`cwd`/`profile_name`/`platform` 的只读映射）；`ctx.on_unload`；`ctx.spawn_task` | 只用这些 |
| (b) 只读数据契约 | `persistence_assembly.open_persistence_reader`（白名单内）读会话行；`sqlite3` 只读打开 `$HERMES_HOME/projects.db`（唯一非 API 耦合，见 §5）；`hermes config get <key>` 或只读解析 `config.yaml` 读全局配置 | 只读、不建库、不迁移、失败即降级 |
| (c) 禁止 | 任何其他 Hermes 内部模块 import；写 Hermes 源码或配置；用 `ctx.state` / `plugin_data_dir()` 存状态 | 永不 |

工程纪律（写进代码评审与测试）：

- **除白名单外零 import**：只 import `hermes_cli/data/plugin_api.json` 里列出的名字（如 `persistence_assembly`）；CI 用 `plugin_api.json` 做静态契约校验。
- **不写 Hermes 全局配置**（不 `hermes config set`、不改 `config.yaml`）。
- **零持久状态**：`hermes plugins remove` 不删 `plugin-data/`，所以不用 `ctx.state` / `plugin_data_dir()`；运行状态只在进程内存。
- **资源可回收**：`ctx.on_unload()` 里取消计时器、终止子进程组、清空缓存；运行中禁用插件时 hook 不一定立即解除（官方说明），回调要能容忍卸载后的状态。
- **fail-closed**：任何判定/读取/解析失败 → 视为未激活或 `not_run`，不抛异常、不影响 Hermes 正常回合。
- **`pre_tool_call` 里零 I/O**：该钩子超时 **fail-closed**（超时会阻断全部工具调用）。

## 3. 已定原则（项目级，不再逐次讨论）

- **生效铁律**：只对「已归属 Hermes 项目 + 项目已设目录」的会话生效；无项目归属的会话完全不激活。装了插件的项目全局生效，不做逐项目询问。
- **文档位置**：项目文档全部放项目目录内（`docs/` 为主；机器状态/缓存进 `.hermes/`），不污染 Hermes 系统；弃坑时删项目目录即可全清。
- **文档维护契约**：架构/设计/roadmap 在关键节点更新、diff 经用户批准；日常小知识走 Hermes memory 自动捕获。
- **checkpoints**：属 Hermes 全局设置，插件**只检测并提示**，不代用户开启。
- **对标对象**：Claude Code 为主，兼顾 Codex CLI、Gemini CLI、Aider、OpenCode、Cline/Roo Code。
- **调研优先**：先做 M0 契约核实（§9），假设不成立就改计划而不是硬写代码。

## 4. 对标：Claude Code 规矩 → 本插件落地

| Claude Code 机制 | 本插件怎么做 |
|---|---|
| CLAUDE.md 每轮自动进上下文 | 不重造：Hermes 已有 AGENTS.md 分层注入；工作流规矩写进项目 `AGENTS.md` + 捆绑技能 |
| Plan Mode（先计划再动手） | 沿用内置 `/plan`（纪律级，非封锁）＋规则集约束；v0.1 不做工具封锁 |
| Stop hook 强制验证 | `pre_verify` 钩子：本轮编辑过代码且未验证时，报告后台测试结果，失败返回 `{"action":"continue","message":...}` 回灌给模型自修（§7.2） |
| 编辑后自动 lint | Hermes 已内置默认开启，不重复做 |
| 检查点 / `/rewind` | **只检测、只提示**（§7.3） |
| 架构/设计/roadmap 关键节点更新 + 人批准 diff | 捆绑技能 + 规则，不自动重写 |
| 探索/审查子代理并行 | 规则集约定用 Hermes 的 `delegate_task`（已有） |
| 权限/信任（hooks 与项目命令需确认） | 自动执行的测试命令**必须由用户显式配置**；探测出的命令只作建议，不默认执行（§7.2 信任模型） |

## 5. 生效判定

- 链：**会话 → 项目（`sessions.project_id`）→ 项目主目录（`projects.primary_path`）**。
- `project_id` 为空、项目不存在/已归档、主目录为空或路径不存在 → **完全不激活**（所有 hook 直接返回）。
- 读取方式（全部只读）：
  - **会话 → `project_id`**：`persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(session_id).as_session_row()["project_id"]`（官方 `hermes_state` 弃用表给出的替代路径；不用已弃用、v0.27 将移除的 `hermes_state.SessionDB`）。
  - **`project_id` → `primary_path`**：标准库 `sqlite3` 以 `mode=ro` 打开 `$HERMES_HOME/projects.db`，执行 `SELECT primary_path FROM projects WHERE id=? AND archived=0`（与核心 `active_project_primary_path()` 的查询一致；核心也只认 `projects.primary_path`，不回退 `project_folders`）。路径需 `resolve()` 后存在且是目录。
  - **本机 v1.0.5 已核实**：`state.db.sessions` 有 `project_id` 列且当前会话有值；`projects.db` 有 `archived` 列与 `primary_path`。其他版本缺列 → 未激活。
  - 耦合治理：查询前 `PRAGMA table_info` 列探测、`PRAGMA user_version` 版本探测；CI 用真实 `projects.db` 做 schema 契约测试；不提供目录白名单逃生口（会弱化生效铁律）。
  - 不采纳「`session.cwd` 或 git 根目录落在项目目录内即激活」的替代方案（会破坏生效铁律）。
- **缓存**：判定结果按 `session_id` 内存缓存（TTL 60 s、LRU 上限），不在每个 hook 里读库。

## 6. 插件形态

### 6.1 目录结构

```
hermes-code-agent/                  # 仓库根 = 插件目录，可整目录安装
├── plugin.yaml                     # 清单（manifest v2）
├── __init__.py                     # register(ctx)：注册 hook / skill / 命令
├── activation.py                   # 生效判定 + 缓存
├── workflow.py                     # 纪律注入（系统提示段 + pre_llm_call）
├── autotest.py                     # 后台测试（记账、代际、防抖、单飞、子进程、回灌）
├── advisor.py                      # 配置体检（只读检测 + 建议命令）
├── cli.py                          # 两个诊断入口
├── skill/SKILL.md                  # 捆绑技能：规则集（单一来源）
├── tests/                          # pytest（隔离 HERMES_HOME）
├── docs/PLAN.md                    # 本文件
└── README.md
```

### 6.2 清单（`plugin.yaml` 要点）

- `manifest_version: 2`、`api_version: 1`、`name`、`version`、`description`、`license`、`homepage`、`tags`。
- `requires_hermes: ">=<已测试版本>"`（加载时硬校验；版本实测后填）。
- `provides_hooks: [pre_llm_call, post_tool_call, pre_verify]`（v0.1 不声明 `pre_tool_call`）。
- `config_schema` 是**扁平映射**（`api_url: {type: str, default: ..., description: ...}`），不是 JSON Schema 嵌套；类型 `str/int/float/bool/list/dict/secret`。
- `config_keys: [checkpoints, agent.max_verify_nudges]`——声明本插件只读的核心配置键（只读，不写）。
- 没有 `entry` 字段：自动发现 `__init__.py` 的 `register(ctx)`。

### 6.3 配置字段（落在 `plugins.entries.hermes-code-agent.settings`）

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `workflow.enabled` | bool | `true` | 是否注入工作流纪律 |
| `workflow.level` | str（`remind` / `strict` / `off`） | `remind` | `remind`=每轮提醒；`strict`=额外要求先给计划再改代码（仍是纪律，不封锁） |
| `autotest.enabled` | bool | `true` | 编辑后是否后台自动跑测试 |
| `autotest.command` | str | `""` | **显式配置的测试命令**（如 `pytest -q`）。留空 = 不自动执行任何命令，只在诊断里给建议 |
| `autotest.allow_detected_command` | bool | `false` | 是否允许自动执行 `hermes verify --detect-only` 探测出的命令 |
| `autotest.fast_command` | str | `""` | 相关测试优先（如 `pytest -q {{paths}}`，`{{paths}}` 替换为本轮改动文件） |
| `autotest.executor` | str（`subprocess` / `terminal_tool`） | `subprocess` | `subprocess`=插件自起子进程（只跑显式命令）；`terminal_tool`=经 `ctx.dispatch_tool("terminal")` 走宿主审批/凭据/脱敏管线（M0 实测可行性） |
| `autotest.timeout_seconds` | int | `120` | 单次后台测试超时（杀进程组，记 `fail/timeout`） |
| `autotest.debounce_seconds` | int | `2` | 连续编辑防抖，合并为一次测试 |
| `autotest.pre_verify_wait_seconds` | int | `3` | `pre_verify` 等正在跑的测试的最长时间（≤ 3 s，超时即走 `running` 分支） |
| `autotest.max_repair_rounds` | int | `2` | 允许「失败 → 修复 → 再验证」的最大轮数（同时受 `agent.max_verify_nudges`（默认 3）与 `attempt` 约束） |
| `docs_contract.enabled` | bool | `true` | 规则集里的文档契约是否启用 |
| `advisor.enabled` | bool | `true` | 配置体检（诊断里列出建议项与可复制命令） |

## 7. 模块设计

### 7.1 纪律注入（workflow.py）

- `ctx.register_system_prompt_section("hermes-code-agent", render_fn)`：新会话写入系统提示（不破 prompt cache）。渲染函数会收到会话信息映射（`session_id`/`conversation_id`/`cwd`/`profile_name`/`platform`），可在此时做首次激活判定。
- `pre_llm_call`：每轮重查激活状态并注入简短上下文（`{"context": ...}`，注入本轮 user message，cache 安全）。用途：① 纪律一行；② 回灌「上一轮改动后自动测试失败 / 仍在运行」的报告（第二通道）。
- 系统提示段**每会话冻结**，压缩后不重算 → 项目归属/目录变化由 `pre_llm_call` 每轮动态判定兜底（已知限制，写入 §7.5）。
- 文本单一来源：都来自 `skill/SKILL.md`。

### 7.2 auto-test（autotest.py）

**信任模型（安全）**

- 只执行用户**显式配置**的 `autotest.command`；自动探测命令默认只展示为建议（除非 `allow_detected_command=true`）。「项目有测试命令」≠「用户允许插件自动执行」。
- 子进程用**最小环境变量白名单**（`PATH`、`HOME`、`LANG`、`TMPDIR`、`VIRTUAL_ENV`/`PYTHONPATH` 等必要项），剥离 `*_API_KEY`/`*_TOKEN`/`*_SECRET`。
- 只在 `terminal.backend=local` 时用 `subprocess` 模式（`hermes config get terminal.backend`，缓存）；否则 `not_run`（宿主机与 docker/ssh 后端环境不一致，结果不可信）。
- 可选 `executor=terminal_tool`：走宿主工具管线（审批/凭据/脱敏），M0 确认可行后启用。
- README 写明威胁模型：插件只跑用户配置的命令、只读访问本地数据库、不写全局配置、不删除测试框架的缓存文件。

**改动记账与代际**

- 权威改动集合来自 `pre_verify` 的 `changed_paths`（Hermes 自己记的 `_turn_file_mutation_paths`）。`post_tool_call` 只用来**提前调度**（看到 `write_file`/`patch` 成功即置脏），不自己维护改动路径。
- `post_tool_call` 的 payload 实测含 `session_id`/`conversation_id`/`turn_id`/`task_id`（`tools/calls.py` 的 `CallIds.hook_kwargs()`）；`pre_verify` 只带 `session_id` → 用 `post_tool_call` 建 `session_id → conversation_id` 映射；内部状态键用 `(profile_name, project_id, conversation_id, turn_id)`，压缩换 `session_id` 后仍能续上。
- **代际与指纹**：每项目单调递增 `generation`，每次改动 +1；测试任务启动时记 `started_generation` 与代码指纹 `hash(project_id, resolved_cmd, sorted[(path, mtime_ns, size, 小文件内容摘要)])`。测试完成时 `generation` 已变 → 结果标 `stale` 丢弃；`pre_verify` 只有代际与指纹一致才采信。
- 模型自己用 `terminal` 跑测试命令时：**取消**正在跑的后台任务；按工具结果里的**退出码**记账（不靠文本判断）——退出码 0 → `pass`，非 0 → `fail` 并刷新缓存；`--help`/`--version`/`--list` 不算测试；只认「有效测试命令 + 退出码 0 + 前后代际一致」。
- 敏感路径（`.env`、`*.pem`、`*.key`、`id_rsa*`、凭据目录）不进入摘要/状态文本，只保留文件名。
- 基线：每会话首次运行结果存为基线；之后只回灌**新增**的失败（基线已有的不报，或摘要注明「改动前已存在」）。

**后台测试任务**（进程内每项目单飞 + 防抖；跨进程不保证）

- `subprocess` 在项目目录运行测试命令（**不经过 `terminal` 工具**）；`start_new_session=True`（POSIX）/ `creationflags=CREATE_NEW_PROCESS_GROUP`（Windows）；超时杀进程组。
- monorepo：`changed_paths` 落在哪个子项目（最近的 `pyproject.toml`/`package.json`/`go.mod` 等）就在哪个目录跑。
- 环境：沿用 Hermes 进程的 `PATH`/venv，避免 pyenv/uv/nvm 下假失败。
- 状态：`pass` / `fail`（子类型 `non_zero` / `timeout` / `spawn_error`，回灌提示按子类型区分：启动失败先查环境，别盲改业务代码）/ `running` / `stale` / `not_run`（未配置/未允许、非 local 后端、插件自身出错——后者只记日志）。**异常绝不算通过。**
- 摘要脱敏（`redact_sensitive_text` 若可用，否则常见模式：`token/secret/password/key=`、`Bearer …`、URL 内凭据）并截断（头 10 行 + 尾 30 行，≤4000 字符且 ≤ 输出字节上限）。
- 内存有界：所有缓存 TTL + LRU（如 256/64 条）。
- 生命周期：`ctx.on_unload()` 取消计时器、终止子进程组、清空缓存。

**两条回灌通道**

1. `pre_verify(session_id, coding, attempt, changed_paths, …)`（快路径、纯内存）：
   - 未激活 / 关闭 / `coding=false` / 本轮无改动 / `attempt >= max_repair_rounds` / 已有通过记录 → `None`；
   - 命中 `fail` → `{"action":"continue","message":"自动测试未通过：…摘要…修好后重跑测试再结束。"}`；
   - 仍在跑 → 最多等 `pre_verify_wait_seconds`（默认 3 s）；仍未完成且还有修复轮次 → `{"action":"continue","message":"自动测试仍在运行，先别结束，稍后确认结果。"}`，否则 `None`；
   - `not_run` / `stale` → `None`（`not_run` 时在消息里注明「未执行自动测试」，不假装测过）。
   - `attempt` 从 0 起算（`turn_stop_gates.py` 里 `_pre_verify_nudges` 初值 0）。
2. 失败发生在收尾之后时：置「待告知」，下一次 `pre_llm_call` 注入 `{"context": "上次改动后自动测试未通过：…"}`（`pre_llm_call` 每轮一次，落在下一轮）。`transform_tool_result` 能否把提示贴进同轮下一个工具结果，作为 M0 验证项。

备注：`pre_verify` 不带 turn/tool-call 身份字段，同一回调跨会话复用同一 worker 槽（最多 3 个遗留 worker 后被跳过）；多个插件注册 `pre_verify` 时先到先得（取第一个非空返回）→ 回调要短、消息要短、被覆盖也无害。

### 7.3 配置体检与诊断（advisor.py / cli.py）

- 两个入口：
  - `hermes code-agent status`（终端 CLI）：插件加载、配置、版本、环境、建议命令。
  - `/code-agent status`（会话内斜杠命令，`ctx.register_command`，能拿到 `session_id`）：当前会话是否激活、命中项目、主目录、开关值、`resolved_cmd`、`cwd`、`PATH`/venv 探测、最近一次测试状态与失败子类型。
- 进程内观测指标（内存）：`last_activation_ms`、`last_pre_llm_ms`、`last_pre_verify_ms`、`worker_state`（idle/debouncing/running/stale_skipped）、`last_error_code`。
- 体检项（只读，给「当前值 → 建议值 → 用户可复制的命令」，**不代改**）：`checkpoints.enabled`、审批/工具授权策略、自动压缩相关开关、`agent.max_verify_nudges`、auto-lint 是否开启。
- 全局 checkpoints 的读取：`ctx.get_config()` 只读插件命名空间，不能读全局 → 用 `hermes config get checkpoints.enabled` 或只读解析当前 Profile 的 `config.yaml`（缓存）。激活项目首次进入且为 `false` 时 `ctx.post_message` 提示一次（每会话一次），文案：「检测到当前 Profile 的全局 checkpoints 配置未启用，请确认当前会话是否需要开启」（全局配置 ≠ 会话级 `--checkpoints` 的生效状态）。

### 7.4 捆绑技能（skill/SKILL.md）

规则集（重建的核心资产）：防呆围栏、小错误审计、测试流程、目录架构与设计文档标准化、文档更新契约、用 `/plan`、用 `delegate_task` 探索隔离。由 `ctx.register_skill` 注册；系统提示段、每轮提醒都引用同一份内容。

`pre_tool_call` 在 v0.1 **不注册**（超时 fail-closed，误伤全局）；v0.1 的约束全部是「提示 + 收尾验证」级。

### 7.5 已知限制

- 系统提示段会话内冻结（压缩后不重算），动态激活靠 `pre_llm_call` 每轮判定。
- `delegate_task` 子会话若无 `project_id` 则不激活（fail-closed），子代理编辑不被本插件记账（M0 确认归属策略）。
- 单飞只保证**进程内**；多个 Hermes 进程同时操作同一项目时不互斥。
- 后台测试与模型继续编辑/自己跑测试共用工作树；只做「模型跑测试即取消后台任务」这一层防护，不做工作树锁。
- 运行中禁用插件时已注册 hook 不一定立即解除（官方说明）。
- Windows 需单独分支（进程组、信号）。

## 8. 验收标准

功能：
- [ ] 非项目会话 / 无主目录的会话：所有 hook 零动作（测试断言）。
- [ ] 激活会话：系统提示含纪律段；`workflow.level` 三档行为有测试。
- [ ] 编辑代码后收尾触发一次测试；失败产生一次 continue；`attempt` 从 0 起算、达上限不再触发（差一错误测试）。
- [ ] 代际测试：测试运行期间再次改文件 → 旧结果标 `stale` 不被采信。
- [ ] 修复闭环：失败 → continue → 修复后再次 `pre_verify` 能确认通过（`max_repair_rounds=2`）。
- [ ] 同一文件连续改两次 / 改了 `autotest.command` → 旧结果不命中（缓存键含 `project_id` + `resolved_cmd` + 指纹）。
- [ ] `autotest.command` 为空时不执行任何探测命令，只在诊断里显示建议。
- [ ] `fast_command` 的 `{{paths}}` 替换正确；超长输出截断；含特殊字符的命令健壮。
- [ ] 状态语义：测试进程非零退出/超时/起不来 → `fail`（带子类型）并回灌；无命令/非 local 后端/插件自身异常 → `not_run`，不提示、只记日志。
- [ ] 人工跑测试：退出码 0 → `pass`，非 0 → `fail` 并刷新缓存，`--help`/`--version` 不误判。
- [ ] 子进程环境变量过滤（无 `*_API_KEY`/`*_TOKEN`）；敏感文件不出现在摘要/状态文本。
- [ ] 插件异常故障注入：强制回调抛错，回合正常完成。
- [ ] 同项目多会话并发隔离；内存 LRU/TTL 上限。
- [ ] 捆绑技能注册成功，内容与系统提示段同源。
- [ ] 两个诊断入口输出字段齐全（含体检建议与可复制命令、`resolved_cmd`/`cwd`/`PATH`、观测指标）。
- [ ] checkpoints 关闭时只提示一次、不写配置。

硬约束：
- [ ] 静态扫描：除白名单外无 Hermes import；无 `hermes config set`；无写 `config.yaml`；无 `ctx.state`/`plugin_data_dir()`；`sqlite3.connect` 必须 `mode=ro`。
- [ ] `hermes plugins doctor` / `hermes plugins validate` 通过。
- [ ] 卸载验收：插件不产生自己的持久状态、不创建插件专属项目配置文件；`ctx.on_unload()` / 卸载时取消计时器、终止后台任务与子进程；`hermes plugins remove` 后 Hermes 配置无改动、`plugin-data/` 下无本插件目录；测试框架自身缓存（`.pytest_cache`、`__pycache__`、`.hermes/environment.json`）允许存在且不得删除。
- [ ] 钩子耗时：无后台任务在跑时 `pre_verify` < 1 s；有任务在跑时 ≤ `pre_verify_wait_seconds`（默认 3 s）。

## 9. 里程碑与路线图

- **M0 契约核实（只读，1～2 天）**：把 §10 表里的假设逐条验证，产出一页「假设验证表」；未通过项按退路改计划，再进入 M1。
- **M1 基础框架**：`activation` + 系统提示段/纪律注入 + 两个诊断入口（含体检）。可独立验收/发布。
- **M2 自动测试执行器**：命令解析、授权、后台任务、超时/进程回收、输出限制与脱敏、状态机、`ctx.on_unload`。可单独灰度。
- **M3 自动纠错闭环**：代际/指纹、`pre_verify` 回灌、修复后再验证、修复轮数上限。命中率不达标则只发布 M1 + M3 的纪律部分。
- **M4 规则、文档与发布**：捆绑技能、`AGENTS.md` 协作、文档维护契约、完整卸载测试、`doctor`/`validate`、README/发布。

**v0.2 候选（均不改核心）**：Plan 锁（`pre_tool_call` 返回 `approve` 级而非 `block`，配 TTL 与 `/code-agent unlock`）；围栏检查（纯内存 O(1)：先读后写、受保护路径、破坏性 git；禁止自动 `git reset --hard`）；收尾审查子代理（改动文件数或 diff 超阈值才建议 `delegate_task` 审查）；`transform_tool_result` 贴 lint 诊断（**最后做**：容易撑爆上下文，先 A/B 实测）。
**v0.3+ 候选**：repo-map（符号图，ctags/AST + 缓存 + 相关性裁剪）。
**不做**：沙箱后端（属用户配置）、`/ship` 交付闭环、auto-review 代理、任何写 Hermes 配置或改核心的项。

## 10. M0 契约核实清单

| # | 假设 | 验证方式 | 不成立时的退路 |
|---|---|---|---|
| 1 | `pre_verify` 的 `attempt` 从 0 起算，payload 含 `changed_paths`/`coding` | 读 `turn_stop_gates.py` + 打日志实跑 | 调整轮数语义 |
| 2 | `post_tool_call` 含 `session_id`/`conversation_id`/`turn_id` | 实跑打日志 | 用 `on_tool_start` 或自建映射 |
| 3 | 收尾时后台测试能跑完（等待窗口命中率） | 2～3 个真实项目实测 | 依赖第二通道；不达标砍 auto-test |
| 4 | `pre_llm_call` 每轮只触发一次 | 实跑打日志 | 第二通道改 `transform_tool_result` |
| 5 | `open_persistence_reader` 可取到会话行与 `project_id` | 实跑 | 退回只读 sqlite 读 `state.db`（耦合变为两个文件） |
| 6 | `projects.db` 结构（`archived`、`primary_path`）与 `PRAGMA` 探测可用 | 实跑 | 调整列探测 |
| 7 | `hermes verify --detect-only --json` 无副作用 | 实跑对比目录 | 自己读 manifest 探测（不写） |
| 8 | `register_system_prompt_section` 渲染函数收到的字段与求值时机 | 读源码 + 实跑 | 明确限制，只靠 `pre_llm_call` |
| 9 | `delegate_task` 子会话是否有 `project_id` | 实跑查库 | 明确不激活子会话 |
| 10 | `terminal.backend` 可用 `hermes config get` 读取 | 实跑 | 只读解析 `config.yaml`（记录为耦合） |
| 11 | `ctx.post_message` 可用及渲染/去重表现 | 实跑 | 改 `pre_llm_call` 注入提示 |
| 12 | `ctx.dispatch_tool("terminal")` 从 hook 线程调用是否走审批、能否拿到退出码 | 实跑 | 只用 `subprocess` 模式 |
| 13 | `ctx.on_unload()` 在 remove/disable 时是否触发、hook 是否立即解除 | 实跑 | 回调用卸载标志位自我保护 |
| 14 | `plugin_api.json` 与 `config_schema` 校验规则（扁平键 `a.b` 是否被接受） | 读源码 + `hermes plugins validate` | 调整键名写法 |
| 15 | 安装/卸载基线：`hermes plugins install` → `doctor`/`validate` → `remove` 后的残留清单 | 实跑 | 更新 §8 验收口径 |

## 11. 效果评估

- 自建 10～20 个小型编码任务（含故意引入的回归），对比装与不装插件：一次通过率、平均轮数、token 消耗、误报回灌率。
- 运行指标：回灌命中率（收尾时测试已完成并失败的比例）、回灌后修复成功率、`not_run` 占比。这是决定默认值（`workflow.level`、`autotest.enabled`）与是否保留 auto-test 的依据。

## 12. 风险与规避

- **Hermes 插件接口/内部漂移**：只用白名单 + 零其他 import；CI 跑 `hermes plugins doctor` / `hermes plugins validate`；读库/取接口全部 try/except 降级 no-op。上一版同名插件就死于内部 API 漂移。
- **hook 超时**：`pre_verify`/`post_tool_call` 等有界钩子默认 30 s fail-open、超时 worker 被丢弃；`pre_tool_call` 超时 fail-closed 会阻断全部工具 → 钩子里不做 I/O，测试在后台子进程跑。
- **`pre_verify` 尾延迟**：等待窗口默认 3 s（可配），超时即走 `running` 分支。
- **自动执行项目命令**：显式配置才跑、最小环境变量、只 local 后端、可切 `terminal_tool` 走宿主审批。
- **等待窗口失配**：两条回灌通道 + 命中率指标；不达标就砍掉 auto-test。
- **自动测试噪声**：Hermes 曾把 `verify_on_stop` 默认关掉（噪声 > 信号）→ 默认只跑一次、只看新增失败、摘要截断、防抖 + 单飞、可整项关闭。
- **多个 `pre_verify` 插件竞争**：先到先得，消息可能被覆盖；短消息，可被覆盖不致命。
- **卸载残留**：不写 `ctx.state`/`plugin_data_dir()`；`on_unload` 回收子进程。
- **基线失败**：首跑基线，只回灌新增失败。
- **并发**：模型自己跑测试即取消后台任务；不做工作树锁；单飞仅进程内。
- **数据层只读耦合**：`projects.db` 列/版本探测；变化 → 不激活；不影响 Hermes 正常运行。
- **测试环境误判**：沿用 `PATH`/venv；诊断暴露 `resolved_cmd`/`cwd`/`PATH`；`spawn_error` 提示先查环境。

## 13. 工程与 CI

- 仓库根即插件目录（`plugin.yaml` + `__init__.py` + 模块），`tests/`、`docs/` 不参与加载。
- 测试用 `pytest`，全部用 `tmp_path` 构造隔离的 `HERMES_HOME` 与假项目目录，不碰真实用户库与全局配置。
- 契约测试（静态 AST 门禁，防回退）：扫描插件源码——除 `plugin_api.json` 白名单外禁止 Hermes import；禁止 `ctx.set_config`、`ctx.state`、`plugin_data_dir()`；禁止写 `config.yaml`；`sqlite3.connect` 必须带 `mode=ro`。
- 单元测试分模块：`test_activation.py`（无项目/归档/目录不存在/仅 cwd 不激活/schema 漂移 fail-closed）、`test_autotest.py`（状态语义、超时杀进程组、防抖单飞、脱敏截断、代际与缓存键、`pre_verify` 快路径与轮数上限）、`test_workflow.py`（三档行为、单行提醒）、`test_cli.py`（两个诊断入口字段）。
- CI（GitHub Actions）：`pytest`；能拿到目标版本 Hermes 的 `plugin_api.json` 时注入做白名单校验；可选 `hermes plugins validate` 冒烟（安装到临时 `HERMES_HOME` 后 validate，未装 hermes 时跳过）。
