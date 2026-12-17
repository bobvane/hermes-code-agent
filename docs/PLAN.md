# hermes-code-agent 开发计划

> 本文是项目的唯一基准文档：项目定位、已定原则、插件设计、开发路线与验收标准。实现代码另起提交。

## 0. 定位

一个**纯插件**，把 Hermes 已有的编程能力（`/plan`、checkpoints、auto-lint、`hermes verify`、AGENTS.md 分层注入、`delegate_task`）**串成默认工作流**——补的是「默认值与流程」，不是「引擎」。

**为什么是这一层**：同一个模型在 Claude Code 里编程更强，差异在外壳（harness）的五个机制——① 项目约定每轮注入上下文；② 编辑后 lint/测试结果自动回灌、当场自修；③ 测试/git/搜索的工具授权不打断工作链；④ 自动压缩与续做保住长任务；⑤ 子代理并行做探索/审查。Hermes 的 ①③④⑤ 以及 lint 反馈、验证执行器、checkpoints、hook 系统**都已经有**，多数只是默认关闭或没串起来；缺的是把这层外壳接成默认流程。本插件只做这层「接线」，不补引擎、不改核心。

## 1. 硬约束（不可违反）

来自项目所有者的两条硬要求：

1. **以 Claude Code（及其他靠前开源客户端）的规矩为蓝本**。
2. **绝不修改 Hermes 核心**。插件必须可装、可卸，卸载后 Hermes 与项目回到装之前的样子。

由此推出的工程纪律（写进代码评审清单与测试）：

- 只用 Hermes **公开插件接口**：`register(ctx)`、hook（`pre_tool_call` / `post_tool_call` / `pre_verify` / `pre_llm_call` 等）、`ctx.get_config` / `ctx.set_config`、`ctx.dispatch_tool`、`ctx.session_cwd()`、`ctx.register_skill`、`ctx.register_cli_command`、`ctx.register_system_prompt_section`。
- **不 import Hermes 内部模块**（只允许 `hermes_cli/data/plugin_api.json` 里列出的名字；首选零 import）。
- **不写 Hermes 全局配置**（不调用 `hermes config set`，不改 `config.yaml`）。
- **零持久状态**：不使用 `ctx.state` / `plugin_data_dir()`（Hermes 的 `hermes plugins remove` 不会删除 `plugin-data/`，用了就会留下残留）。运行状态只在进程内存里；项目文档只放项目目录内。
- 失败即静默不激活（fail-closed），任何异常不得影响 Hermes 正常回合。
- 不在 `pre_tool_call` 里做任何 I/O：该钩子超时 **fail-closed**（超时会阻断全部工具调用，`hermes_cli/plugins_dispatch.py`）。

## 2. 对标：Claude Code 规矩 → 本插件落地

| Claude Code 机制 | 本插件怎么做 |
|---|---|
| CLAUDE.md 每轮自动进上下文 | 不重造：Hermes 已有 AGENTS.md 分层注入；工作流规矩写进项目 `AGENTS.md` + 捆绑技能 |
| Plan Mode（先计划再动手） | 沿用 Hermes 内置 `/plan`（纪律级，非封锁）＋规则集约束；v0.1 不做工具封锁 |
| Stop hook 强制验证 | `pre_verify` 钩子：本轮编辑过代码且未验证时，跑项目测试；失败返回 `{"action":"continue","message":...}` 回灌给模型自修 |
| 编辑后自动 lint | Hermes 已内置默认开启，不重复做 |
| 检查点 / `/rewind` | **只检测、只提示**（见 §6.3），不代用户改配置 |
| 架构/设计/roadmap 文档关键节点更新 + 人批准 diff | 捆绑技能 + 规则，不自动重写（采用「关键节点更新 + 人批准 diff」的方式，不赌自动改文档的质量） |
| 探索/审查子代理并行 | 规则集约定用 Hermes 的 `delegate_task`（已有） |

## 2.1 已定原则（项目级，不再逐次讨论）

- **生效铁律**：只对「已归属 Hermes 项目 + 项目已设目录」的会话生效；无项目归属的会话完全不激活。装了插件的项目全局生效，不做逐项目询问。
- **文档位置**：项目文档全部放项目目录内（`docs/` 为主；机器状态/缓存进 `.hermes/`），不污染 Hermes 系统；用户弃坑时删项目目录即可全清。
- **文档维护契约**：架构/设计/roadmap 在关键节点更新、diff 经用户批准；日常小知识走 Hermes memory 自动捕获。
- **checkpoints**：属于 Hermes 全局设置，插件**只检测并提示**，不代用户开启（见 §6.3）。
- **对标对象**：Claude Code 为主，兼顾 Codex CLI、Gemini CLI、Aider、OpenCode、Cline/Roo Code。

## 3. 生效判定（生效铁律的实现）

- 链：**会话 → 项目（`state.db.sessions.project_id`）→ 项目 primary folder（`projects.db.projects.primary_path`）**。
- `project_id` 为空、项目不存在/已归档、primary folder 为空或路径不存在 → **完全不激活**（所有 hook 直接返回）。
- 读取方式（全部只读，不写、不建库、不迁移）：
  - **会话 → `project_id`**：用公开白名单里的 `persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(session_id).as_session_row()["project_id"]`（`plugins` 指南「`hermes_state` deprecated」一节的官方替代路径；不使用已弃用、将于 v0.27 移除的 `hermes_state.SessionDB`）。
  - **`project_id` → `primary_path`**：没有公开 API（`hermes_cli.projects_db` 不在 `plugin_api.json` 白名单）→ 用标准库 `sqlite3` **只读**（`mode=ro`）打开 `$HERMES_HOME/projects.db` 查 `projects.primary_path`，仅校验该路径存在且是目录。这是本插件**唯一**的数据层只读耦合点。
  - 不 import 任何 Hermes 内部模块。
  - 任一步失败、列缺失、项目归档、路径不存在 → 视为未激活并记 debug 日志（fail-closed）。
  - 不采纳「用 `session.cwd` 或 git 根目录落在项目目录内即激活」的替代方案：那会改变生效铁律（无项目归属的会话必须完全不激活）。

## 4. 目录结构

```
hermes-code-agent/                  # 仓库根（= 插件源码，可整目录安装）
├── plugin.yaml                     # 清单：name/version/description/provides_hooks/config_schema
├── __init__.py                     # register(ctx)：注册 hook / skill / CLI
├── activation.py                   # 生效判定（会话→项目→目录）+ 缓存
├── workflow.py                     # 纪律注入（system prompt section + pre_llm_call）
├── autotest.py                     # 改动记账（post_tool_call）+ 收尾验证（pre_verify）
├── checkpoints_hint.py             # 只读检测 checkpoints 并提示
├── cli.py                          # `hermes code-agent status` 诊断命令
├── skill/SKILL.md                  # 捆绑技能：规则集（围栏/小错误审计/测试流程/文档规范）
├── tests/                          # 单测：用临时 HERMES_HOME 走真实发现路径
├── docs/                           # 本项目文档（本文件所在处）
└── README.md
```

说明：插件代码与项目文档同处一个仓库（文档要求放在项目目录内；Hermes 安装插件按目录拷贝，`docs/` 不影响加载）。

## 5. 配置字段（`plugin.yaml` 的 `config_schema`，落在 `plugins.entries.hermes-code-agent.settings`）

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `workflow.enabled` | bool | `true` | 是否注入工作流纪律 |
| `workflow.level` | str（choices: `remind` / `strict` / `off`） | `remind` | `remind`=每轮提醒规则；`strict`=额外要求先给计划再改代码（仍是纪律，不封锁） |
| `autotest.enabled` | bool | `true` | 收尾是否自动跑测试 |
| `autotest.command` | str | `""` | 留空=自动探测（`hermes verify --detect-only --json` 的 `test` 命令）；可填如 `pytest -q` |
| `autotest.timeout_seconds` | int | `120` | 单次后台测试超时（超时杀进程组，按失败回灌） |
| `autotest.debounce_seconds` | int | `2` | 连续编辑的防抖等待，合并为一次测试 |
| `autotest.max_attempts` | int | `1` | 每轮最多回灌几次（同时受 Hermes `agent.max_verify_nudges`（默认 3）与 `pre_verify` 的 `attempt` 约束） |
| `docs_contract.enabled` | bool | `true` | 规则集里的文档契约是否启用 |
| `checkpoints_hint.enabled` | bool | `true` | 未开 checkpoints 时提示一次 |

## 6. 模块设计

### 6.1 纪律注入（workflow.py）

- `ctx.register_system_prompt_section("hermes-code-agent", render_fn)`：新增会话冻结写入系统提示（不破 prompt cache）。内容：工作流纪律提要 + 指向捆绑技能与项目 `AGENTS.md`。
- `pre_llm_call`：仅激活项目追加简短上下文（返回 `{"context": ...}`，注入本轮 user message，cache 安全）。用途：本轮若有未验证改动，提醒「收尾前先跑测试」；每轮限一行，防噪声。
- 内容全部来自捆绑技能的规则集（单一来源），避免提示词两处漂移。

### 6.2 auto-test（autotest.py）

设计要点：`pre_verify` 是**超时有界**钩子（默认 30 s，超时 worker 被丢弃、fail-open，见 `hermes_cli/plugins_dispatch.py`），所以绝不在其中同步跑测试；测试在后台跑，`pre_verify` 只读内存缓存、瞬间返回。

- **改动记账**（`post_tool_call`，有界观察者）：
  - `write_file` / `patch` / `execute_code` 成功 → 记录本轮（`turn_id`）改动路径；置脏，触发后台测试任务。
  - `terminal` 命令匹配测试（`pytest|npm test|pnpm test|go test|cargo test|mvn test|make test|…`）→ 记为「本轮已人工验证」，并按结果更新缓存。
- 结果三态，**异常绝不算通过**：`pass` / `fail`（测试命令非零退出、超时、测试进程起不来）/ `not_run`（没有可用测试命令、或插件自身代码出错——后者只记日志，不当作测试结论）。
- **后台测试任务**（每项目单飞 + 防抖 `debounce_seconds`）：
  - 用 Python `subprocess` 在项目目录直接运行测试命令（**不经过 `terminal` 工具** → 不触发危险命令审批、不占工具回路、hook 线程里也不会有回调缺失问题）。`start_new_session=True`，超时杀进程组。
  - 测试命令解析：`autotest.command` → 否则 `hermes verify --detect-only --json` 的 `test` 命令（探测结果 Hermes 自己会缓存到项目 `.hermes/`，插件不另存）→ 都没有则不做。
  - 结果（pass/fail/timeout + 截断摘要）按「改动路径集合的哈希」写入进程内存缓存；同一时刻同一项目只跑一个任务（单飞），新改动到来时置「需重跑」。
  - 摘要在写入缓存前**脱敏**（`redact_sensitive_text` 若在白名单内可用，否则按常见模式：`token/secret/password/key=`、URL 内凭据）并截断（头 10 行 + 尾 30 行，≤4000 字符）。
- **收尾验证**（`pre_verify(session_id, coding, attempt, changed_paths, …)`，快路径、纯内存）：
  1. 未激活 / 关闭 / `coding=false` / 本轮无改动 / `attempt >= autotest.max_attempts` → 返回 `None`。
  2. 本轮已有通过的测试记录（哈希一致）→ 返回 `None`。
  3. 缓存命中失败（哈希一致）→ 返回 `{"action":"continue","message":"自动测试未通过：…摘要…修好后重跑测试再结束。"}`。
  4. 测试仍在跑 → 最多等 ~15 s（保证在 30 s 钩子预算内）；仍未完成 → 返回 `None`（放行，不卡死回合）；`not_run` → 返回 `None`，但在续聊消息里注明「未执行自动测试」（不假装测过）。
- 备注：`pre_verify` 不带 turn/tool-call 身份字段，同一回调跨会话复用同一 worker 槽（最多 3 个遗留 worker 后被跳过）；因此回调必须短、可被跳过。`pre_verify` 多个插件「先到先得」（`hermes_cli/plugins.py` `get_pre_verify_continue_message` 取第一个非空返回）；消息要短、可被其他插件覆盖也无害。Hermes 内置的 `agent.max_verify_nudges` 默认 3 也会封顶。

### 6.3 checkpoints 提示（checkpoints_hint.py）

- 激活项目首次进入时只读检测 `checkpoints.enabled`（读 `config.yaml`，或 `ctx.get_config` 取不到时读只读配置）；为 `False` 时通过 `ctx.post_message` / 提示文本**提示一次**：「本项目未开启 Hermes checkpoints，如需 /rollback 回滚请在 Hermes 设置中开启」。
- **不修改该设置**（硬约束 2）。

### 6.4 捆绑技能（skill/SKILL.md）

规则集（重建的核心资产）：防呆围栏、小错误审计、测试流程、目录架构与设计文档标准化、文档更新契约、用 `/plan`、用 `delegate_task` 探索隔离。由 `ctx.register_skill("hermes-code-agent", skill/SKILL.md)` 注册，只在激活项目由规则提示使用。

`pre_tool_call` 在 v0.1 **不注册**（超时 fail-closed，误伤全局）；v0.1 的约束全部是「提示 + 收尾验证」级。

### 6.5 诊断命令（cli.py）

- `hermes code-agent status`：打印当前会话是否激活、命中哪个项目、primary folder、各开关值、探测到的测试命令、最近一次 auto-test 结果。只读，不做任何修改。

## 7. 验收标准

功能：
- [ ] 非项目会话 / 无 primary folder 的会话：所有 hook 零动作（有测试断言）。
- [ ] 激活会话：系统提示含纪律段；编辑代码后收尾触发一次测试；失败产生一次 continue 消息；`attempt` 达上限不再触发。
- [ ] `autotest.command` 覆盖探测值；超时按配置截断。
- [ ] checkpoints 关闭时只提示不写配置。

硬约束：
- [ ] `grep` 插件源码：无 Hermes 内部 import，无 `hermes config set`，无写 `config.yaml`。
- [ ] `hermes plugins doctor` / `hermes plugins validate` 通过。
- [ ] 卸载验收：`hermes plugins remove hermes-code-agent` 后，Hermes 配置无改动、项目目录无新增文件、`$HERMES_HOME/plugin-data/` 下无本插件目录（插件不写任何持久状态）。
- [ ] 钩子耗时断言：`pre_verify` 回调在无缓存命中时 < 1 s（不阻塞回合）；后台测试不占用 hook 线程。
- [ ] 三态语义测试：测试进程非零退出/超时 → 记为 `fail` 并回灌（绝不当 `pass`）；无测试命令或插件自身异常 → `not_run`，不提示、只记日志。

## 8. 路线图

- **v0.1**：§6 全部（生效判定、纪律注入、后台 auto-test + `pre_verify` 收尾验证、checkpoints 提示、捆绑技能、status 命令）。
- **v0.2（候选，均不改核心）**：
  - Plan 锁：`pre_tool_call` 对写类工具返回 `approve` 级指令（不是 `block`），配 `/code-agent unlock` 与 TTL，避免把人锁死；纯内存判断、可一键关闭。
  - 围栏检查（`pre_tool_call`，纯内存 O(1)）：先读后写提醒、受保护路径、破坏性 git 命令。
  - 收尾审查子代理：`pre_verify` 的 continue 消息要求用 `delegate_task` 做一次代码审查。
  - `transform_tool_result`：把内置 lint 诊断追加进工具结果（若实测有价值）。
  - 围栏规则里明确禁止插件自动执行 `git reset --hard` 或任何全树回滚。
  - README / 文档补全。
- **v0.3+ 候选**：repo-map（符号图，ctags/AST + 缓存 + 相关性裁剪，成本最高、收益待验证）。
- **不做**：沙箱后端（属用户配置）、`/ship` 交付闭环、auto-review 代理、任何需要写 Hermes 配置或改核心的项（含自动开启 checkpoints）。

## 9. 风险与规避

- **Hermes 插件接口/内部漂移**：只用公开面 + 零内部 import；CI 跑 `hermes plugins doctor` / `hermes plugins validate`；读库/取接口全部 try/except 降级 no-op。上一版同名插件就死于内部 API 漂移。
- **hook 超时**：`pre_verify`、`post_tool_call` 等有界钩子默认 30 s fail-open、超时 worker 被丢弃（`plugins.hook_callback_timeout`）；`pre_tool_call` 超时 fail-closed 会阻断全部工具。→ 钩子里不做 I/O，测试在后台子进程跑。
- **多个 `pre_verify` 插件竞争**：先到先得，本插件的消息可能被别的插件抢先覆盖；消息短、可被覆盖不致命。
- **卸载残留**：`hermes plugins remove` 不删 `plugin-data/`（官方文档明说状态可跨 remove 存活）→ 本插件**不写 `ctx.state` / `plugin_data_dir()`**，状态全在内存。
- **自动测试噪声**：Hermes 曾把 `verify_on_stop` 默认关掉（配置迁移注释：噪声 > 信号），说明自动验证的信噪比是关键 → 默认只跑一次、只看失败、摘要截断、防抖 + 单飞、可整项关闭。
- **后台测试成本/资源**：`subprocess` 超时杀进程组；大仓库限制 `timeout_seconds`；失败只回灌一次。
- **数据层只读耦合**：`state.db` / `projects.db` 表结构变化 → 视为不激活；不影响 Hermes 正常运行。
