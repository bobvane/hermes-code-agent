# hermes-code-agent 设计草稿（M0 后定稿）

> 状态：调研阶段草稿（已按 Hermes v1.1.1 复核，对应 PLAN v1.5）。只写实现层细节；产品定位、约束、里程碑、验收口径见 `docs/PLAN.md` v1.5。M0 核实后本文才定稿。

## 1. 模块

| 模块 | 职责 |
|---|---|
| `plugin.yaml` | manifest v2 清单 |
| `__init__.py` | 优先用 **`hermes_sdk`**：`plugin = Plugin()`，`@plugin.on(turn.before_start)` / `@plugin.on(turn.before_verify)`、`@plugin.system_prompt_section(...)`、`@plugin.command(...)`、`@plugin.cli_command(...)`、`@plugin.skill(...)`、`@plugin.setup`（`ctx.on_cleanup` 收尾）；旧 `register(ctx)` 写法作退路。持有进程内状态 |
| `api_sdk.py` / `api_legacy.py` | 两个**薄适配层**（SDK 优先、legacy 退路），把 host 接口映射到同一套内部核心；业务逻辑只写一份 |
| `project_binding.py` | 例外 E-1 的唯一落点：会话→`project_id`（`open_persistence_reader`）与 `project_id`→`primary_path`（只读 sqlite），列/版本探测，失败即 `None` |
| `activation.py` | 生效判定 + 缓存与主动失效（调用 `project_binding`） |
| `workflow.py` | 系统提示段 + `pre_llm_call` 每轮提醒与任务状态提示 |
| `verifier.py` | 同步验证：命令解析/校验、argv 执行、超时杀进程组、快照指纹、状态机、回灌消息 |
| `advisor.py` | 配置体检（只读） |
| `cli.py` | `hermes code-agent status` 与 `/code-agent status` |
| `skill/SKILL.md` | 规则集（单一来源） |

v0.1 **不注册** `post_tool_call`、`pre_tool_call`、`transform_tool_result`。

### SDK ↔ legacy 适配映射（一份核心，两种壳）

| 功能 | SDK（首选） | legacy（退路） | 统一内部行为 |
|---|---|---|---|
| 收尾验证 | `@plugin.on(turn.before_verify)`，返回 `ContinueTurn` 或 `None` | `pre_verify` 返回 `{"action":"continue","message":...}` 或 `None` | `core.verify(session_id, coding, attempt, changed_paths)` |
| 每轮注入 | `@plugin.on(turn.before_start)` 返回 `AddContext` | `pre_llm_call` 返回 `{"context":...}` | `core.reminder_text(...)` |
| 系统提示段 | `@plugin.system_prompt_section(id, renderer)` | `ctx.register_system_prompt_section(id, renderer)` | `core.prompt_section(session_info)` |
| 斜杠命令 | `@plugin.command("code-agent")` | `ctx.register_command(...)` | `core.status_text(...)` |
| CLI 子命令 | `@plugin.cli_command("code-agent status")` | `ctx.register_cli_command(...)` | `core.cli_status(...)` |
| 捆绑技能 | `@plugin.skill(name, path)` | `ctx.register_skill(name, path)` | 同一 `skill/SKILL.md` |
| 设置读取 | `services.settings.get(key, default)` | `ctx.get_config(key, default)` | `core.setting(key)` |
| 卸载清理 | `@plugin.setup` 的 `ctx.on_cleanup(...)` | `ctx.on_unload(...)` | `core.shutdown()` |

（具体签名/返回结构以 M0 对照 v1.1.1 SDK 源码与实测为准；`ContinueTurn` 的构造参数在 M0 确认。）

## 2. activation.py

- `resolve(session_id)` → `ActivationResult(active, project_id, primary_path, reason)`。
- 读取：
  1. `persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(sid).as_session_row()["project_id"]`；
  2. `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` 查 `SELECT primary_path FROM projects WHERE id=? AND archived=0`；
  3. `Path(p).resolve()` 后必须是目录。
- 缓存：`session_id → (expires_at, result)`，TTL 10 s + LRU 256；`pre_llm_call` 每次复核并失效（`project_id` 变了、项目归档、目录消失 → 立即失效）。
- `resolve_command(project_id, slug, primary_path)`：`autotest.commands` 是 dict，键允许 `project_id`、项目 `slug`、主目录绝对路径；按 **id → slug → 路径** 顺序首个命中返回其 argv 列表；值必须是 `list[str]` 且非空，否则视为未配置；诊断里输出命中的键。
- 任何异常 → `active=False` 并记 debug；不抛出。
- 子代理：若子会话 `project_id` 为空 → `active=False`（M0 确认是否存在可核实的继承字段）。

## 3. workflow.py

- `ctx.register_system_prompt_section("hermes-code-agent", render)`：`render(session_info)` 返回纪律摘要（≤ 限制字数，来自 `SKILL.md`）；冻结于新会话。
- `pre_llm_call(session_id, user_message, is_first_turn, platform, …)`：
  1. 复核激活（§2）；
  2. 激活且 `workflow.enabled` 且非 `off` → 返回 `{"context": "<一行提醒 + 任务状态文件路径提示>"}`；否则 `None`；
  3. 激活首次进入且全局 `checkpoints.enabled=false` → `ctx.post_message` 提示一次（每会话一次，内存去重）。
- 任务状态提示：仅提示模型按规则集维护 `.hermes/code-agent/{current-task.md,decisions.md,verification.md}`；插件不写这些文件。

## 4. verifier.py（同步验证）

```
on_pre_verify(session_id, coding, attempt, changed_paths, ...):
  if not active or not autotest.enabled or not coding: return None
  if attempt > max_repair_rounds: return None     # attempt 从 0 起：0=初始验证，1..N=修复后复验
  cmd = resolve_command(project_id, slug, primary_path)   # 见下「命令匹配规则」；未配置 → None
  if not cmd: return None
  if backend != local: return None                 # host_settings 或 config get
  if platform != POSIX: return None                # Windows v0.1: not_run(platform_unsupported)
  if not acquire_slot(project_id): return None     # 并发上限 → not_run(busy)
  deadline = now() + min(timeout_seconds, hook_budget - 5)
  snap1 = fingerprint(project_id, changed_paths, budget=2s)
  if snap1 is UNAVAILABLE: return not_run("fingerprint_unavailable")   # 权限/超预算/越界
  try:
    res = run_argv(cmd, cwd=primary_path, deadline=deadline, env=minimal_env())
  finally:
    reap_group()                                   # 杀组 + 扫同组残留 + join 读线程(≤2s)
  snap2 = fingerprint(project_id, changed_paths, budget=2s)
  # 结果判定优先级：spawn_error > timeout > stale > fail(non_zero) > pass
  if res.spawn_error: return continue_msg(f"测试无法启动：{res.error}；请检查环境后用 terminal 运行。")
  if res.timed_out:
      note = "（且期间被监控文件有变化）" if snap2 != snap1 else ""
      return continue_msg(f"自动测试超时（>{N}s）{note}，请用 terminal 跑完整测试并修复后结束。")
  if snap2 != snap1: notify_unverified("stale"); return None
  if res.returncode == 0: record(pass); return None
  return continue_msg(f"自动测试未通过（{cmd}）：{res.summary} 修复后重跑测试再结束。")
```

**当轮可见提示**：`stale`/`not_run` 时调用 `ctx.post_message`（SDK：`ctx.session.post`）发一条短提示「自动验证未完成（原因：…），本次未验证」；`/code-agent status` 显示最近结果与原因；状态只在当前插件进程内保留（重启不保证可查）。`post_message` 在钩子线程不可用时按 PLAN §6 退路处理。

要点：

- **命令**：`autotest.commands` 键为 `project_id` / `slug` / 主目录路径 → argv 列表（如 `["pytest","-q"]`），匹配规则见下；`subprocess.Popen(cmd, shell=False, ...)`，不经 shell；拒绝空列表/non-str 项。
- **预算**：**整个回调**有 deadline = `min(timeout_seconds, hook_budget − 5)`（默认钩子 30 s → ≤25 s）；其中指纹每次 ≤2 s、回收/读线程 join ≤2 s，测试命令用剩余时间；`changed_paths` ≤200 条、单路径 ≤4096 字符。M0 实测钩子阻塞安全性。
- **终端后端**：SDK `services.host_settings.get("terminal.backend")` 公开只读（白名单允许项）；legacy 退路 `hermes config get terminal.backend`。
- **环境**：白名单 `PATH`、`HOME`、`LANG`、`LC_ALL`、`TMPDIR`、`VIRTUAL_ENV`、`PYTHONPATH`；剔除 `*_API_KEY`、`*_TOKEN`、`*_SECRET`。
- **进程（平台分支写死）**：**POSIX（v0.1 支持）**：`start_new_session=True`；超时 `os.killpg(pgid, SIGKILL)` 杀整组；**正常退出后也扫一次组内残留**（`killpg(pgid, 0)` 有存活则杀掉并在状态里标注）；`on_cleanup`/`on_unload` 回收仍在跑的子进程。**边界**：自行 `setsid()` 逃出新会话的后代无法追踪（不做 cgroup 级保证，文档写明）。**Windows（v0.1 不支持自动验证）**：直接 `not_run`（`platform_unsupported`），不启动子进程、不以「只杀父进程」冒充完整清理；Job Object（`CreateJobObject` + `AssignProcessToJobObject` + `TerminateJobObject`）进程树回收列入 M4。
- **输出采集**：不用无界 `communicate()`。读线程/选择器把 stdout+stderr 合流，分别保留头 10 行 & 尾 30 行缓冲（裸文本总上限 256 KB），超出部分丢弃并标 `… truncated …`；达到上限后继续排空管道直到进程退出（防管道写满死锁）；采集线程异常只记日志，不跳过超时杀进程；内存里永不保留完整输出。
- **并发**：进程内全局信号量上限 2 个验证子进程、同一项目 1 个；拿不到许可 → 本次 `not_run`（`busy`）。
- **命令匹配规则**（PLAN 与本文一致）：`autotest.commands` 键可为 `project_id`、项目 `slug`（DB 唯一）或主目录绝对路径；按 **id → slug → 路径** 顺序取首个命中；路径比较前 `resolve()` + `normpath`（Windows 再 `normcase` 忽略大小写，分隔符统一为 `/` 再比）；多个键同时命中时用优先级高的并**告警被遮蔽的键**；项目迁移后路径键失配 → 诊断显示「未命中任何键」并提示重新绑定；值必须是非空 `list[str]`。
- **指纹**：`changed_paths`（`pre_verify` 传入）+ 项目根清单文件（`pyproject.toml`、`package.json`、`pytest.ini`、`tox.ini`、`setup.cfg`、`go.mod`、`Cargo.toml`）。**能力边界**：`pass` 只表示「退出码 0 + 被监控集合前后一致」，不表示整个工作区无外部修改；不是安全沙箱，有 TOCTOU 理论窗口（检查后读取前被替换），只做尽力而为的完整性校验。
  - **路径安全**：每项 `resolve()` 后必须 `relative_to(project_root.resolve())`（Windows `os.path.normcase` 归一化比较），拒绝 `../` 穿越与指向项目外的符号链接。**正常删除**：`changed_paths` 里不存在的文件记 `absent`（不是错误、不降级）；权限等读取错误才 `not_run`。
  - **完整性**：改动文件做内容 `sha256`（不只看 `mtime_ns,size`：改回相同大小或还原时间戳也能发现）；项目清单文件同样哈希；总读取预算默认 8 MB，超预算 → `not_run`。
  - 返回 `None` 表示读不到/不安全，按 `not_run` 处理（绝不当作 `pass`）。
- **状态**：执行状态 `queued/running/completed`（同步执行下只在内部瞬时存在）；验证结果 `pass/fail/timeout/stale/not_run`（`fail` 子类型 `non_zero`/`spawn_error`）；判定优先级 `spawn_error > timeout > stale > non_zero > pass`；`not_run` 含原因 `no_command`/`busy`/`fingerprint_unavailable`/`platform_unsupported`/`backend_unsupported`/`internal_error`。`stale`/`not_run` 当轮 `post_message` 提示 + 诊断可见；不当作通过；只在进程内保留。
- **输出**：`redact_sensitive_text`（若白名单可用）或常见模式（`token/secret/password/key=`、`Bearer …`、URL 凭据）+ 头 10 行/尾 30 行 + ≤4000 字符 + 字节上限。
- **无基线**：首次也如实报告失败，摘要附「若为改动前已存在，请说明」。
- **manual 测试不记账**：只信插件自己子进程的退出码。
- **轮数语义**：`max_repair_rounds = N` → 自动验证最多 N+1 次（初始 `attempt=0`，修复后 `attempt=1..N`）；`attempt > N` 不再验证；同时受宿主 `max_verify_nudges`（默认 3）限制。
- **状态语义**：

| 状态 | 含义 | 是否算通过 | 用户/模型可见方式 |
|---|---|---|---|
| `pass` | 退出码 0 且指纹前后一致 | 是 | 放行；诊断记录 |
| `fail` | 非零退出（带 `non_zero`/`spawn_error` 子类型） | 否 | `continue` 回灌摘要 |
| `timeout` | 超过 `timeout_seconds`，杀进程组 | 否 | `continue` 回灌「请自己跑完整测试」 |
| `stale` | 测试前后指纹不一致 | 否 | 放行但在诊断/下轮提醒里标 `stale` |
| `not_run` | 未配置命令/非 local 后端/指纹不可用/插件自身异常 | 否 | 放行，诊断显示 `not_run` 与原因 |

## 5. advisor.py / cli.py

状态只在当前插件进程内保留：Hermes 重启/插件重载后「最近验证结果」清空（不承诺跨重启持久化）。

- 体检项：`checkpoints.enabled`、审批/工具授权、自动压缩开关、`agent.max_verify_nudges`、auto-lint；逐项「当前值 → 建议值 → 可复制命令」，不代改。
- 观测：`last_activation_ms`、`last_pre_llm_ms`、`last_pre_verify_ms`、`last_verify_result`、`last_error_code`（进程内存）。
- `hermes code-agent status`：用 `ctx.register_cli_command(name="code-agent", help="…", setup_fn=_setup, handler_fn=_handler)` 注册 argparse 子树（`code-agent status`）；输出插件版本、`requires_hermes`、各开关、`autotest.commands` 的键与命中键、当前全局体检值。
- `/code-agent status`（`ctx.register_command("code-agent", …)`，能拿到 `session_id`）：会话激活状态/原因、项目/主目录、探测到的建议测试命令、最近验证结果与摘要预览（含 `stale`/`not_run` 原因）。

## 5.5 AGENTS.md 集成（不重造）

Hermes 原生已将项目上下文文件注入系统提示（v1.1.1 `agent/prompt_builder.py`，行为与 v1.0.5 一致）：AGENTS.md 按「git 根 → cwd」目录链加载（每目录 `AGENTS.override.md` > `AGENTS.md` > `agents.md` 首个非空），再 CLAUDE.md（cwd）、`.cursorrules`；20k 字符上限、超长头尾截断；写 AGENTS.md 是受保护路径（需用户批准）；`hermes --ignore-rules` 可关闭。

- 插件**不实现** AGENTS.md 加载/注入。
- 插件系统提示段的职责只剩：规则集指引（`register_skill("hermes-code-agent", …)` 的技能名）+ 一句「项目规则见 `<primary_path>/AGENTS.md`」；当会话 cwd 不在项目根内（链到 cwd 为止，可能没加载）时，明确提示模型去读该文件。
- M0 核实：注入时机与顺序、子代理是否继承、cwd 与项目根不一致时行为、`--in DIR` 的效果。

## 6. skill/SKILL.md 纲要

- 流程：理解 → `/plan` → 小步修改 → 验证 → 修复 → 审查 → 文档 → 交付。
- 文档契约：架构/设计/roadmap 关键节点更新，diff 请用户批准；文档放 `docs/`。
- 任务状态：`.hermes/code-agent/current-task.md`（目标/已完成/剩余）、`decisions.md`（已定约束）、`verification.md`（测试与结果）。
- 多代理：Explorer 只读；Implementer 写；Reviewer 审；Tester 验证；同一文件串行、不同文件可并行；Git 操作由主代理统一执行；子代理编辑须主代理复验。
- 禁止：破坏性 git（`reset --hard`、强推）、未授权改全局配置、泄露密钥。

## 7. 配置（v0.1）

`workflow.enabled`、`workflow.level`（`off`/`remind`/`strong`，`strong` 仅提示级）、`autotest.enabled`、`autotest.commands`（dict：键 `project_id`/`slug`/主目录路径 → argv 列表）、`autotest.timeout_seconds`（20，暂定，M0 实测后定）、`autotest.max_repair_rounds`（2）、`advisor.enabled`。`config_schema` 用扁平映射与上述类型（dict 用 JSON 编辑器）。

## 9. M0 契约核实清单

| # | 假设 | 验证方式 | 不成立时退路 |
|---|---|---|---|
| 1 | `pre_verify` 在钩子里同步阻塞 ≤20 s 安全（worker 槽、超时 30 s fail-open、先到先得） | 读 `plugins_dispatch.py`/`turn_stop_gates.py` + 实跑 | 缩短预算或改「只提示模型自己跑」 |
| 2 | `pre_verify` payload：`session_id`、`coding`、`attempt`（从 0 起）、`changed_paths` | 打日志实跑 | 调整依赖字段 |
| 3 | `open_persistence_reader` 可读会话行 `project_id` | 实跑 | 只读 sqlite 读 `state.db`（耦合增为 2 个文件） |
| 4 | `projects.db`：`archived`、`primary_path` 列 + `PRAGMA` 探测可用 | 实跑 | 调整列探测 |
| 5 | `terminal.backend` 可用 `hermes config get` 读取 | 实跑 | 只读解析 `config.yaml` |
| 6 | `register_system_prompt_section` 渲染函数字段与求值时机 | 读源码 + 实跑 | 明确限制，只靠 `pre_llm_call` |
| 7 | `pre_llm_call` 每轮触发一次、可返回 `context` | 实跑 | 只靠系统提示段 |
| 8 | `ctx.post_message` 可用与去重表现 | 实跑 | 改 `pre_llm_call` 提示 |
| 9 | `ctx.on_unload()` 在 remove/disable 时触发 | 实跑 | 回调自检卸载标志 |
| 10 | `register_command` 斜杠命令能拿到 `session_id` | 实跑 | 只保留 CLI 诊断 |
| 11 | `delegate_task` 子会话的 `project_id` 字段情况 | 实跑查库 | 子会话一律不激活 |
| 12 | `config_schema` 离线校验规则（扁平 `a.b` 键、dict 类型） | `hermes plugins validate` | 调整键名 |
| 13 | 安装/卸载基线：install → doctor/validate → remove 残留清单 | 实跑 | 更新验收口径 |
| 14 | `register_skill` 在会话中可被模型发现并使用 | 实跑 | 改注入方式 |
| 15 | Hermes 版本兼容矩阵（最低/最高） | CI | 收紧 `requires_hermes` |
| 16 | AGENTS.md 原生注入：目录链、注入时机/顺序、子代理是否继承、cwd≠项目根时的行为（`--in DIR`） | 读 `prompt_builder.py` + 实跑 | 插件在系统提示段补读 `<primary_path>/AGENTS.md` |
| 17 | `project_id` / `slug` 在删项目重加、换 `HERMES_HOME` 后是否稳定 | 实跑 | 配置改以路径为键，诊断提示重绑 |
| 18 | 同步验证压力测试：正常/超时/多子进程回收/两会话并发/卸载无残留；Windows 进程组 | 实跑 | 缩短默认超时或降级为「只提示模型自己跑」 |
| 19 | 指纹路径安全：符号链接逃逸、大小写差异、被删/被替换文件 | 单测 + 实跑 | 收紧为拒绝并 `not_run` |
| 20 | `hermes_sdk`（beta）覆盖所需全部面（`pre_verify`→`ContinueTurn`、`pre_llm_call`→`AddContext`、`system_prompt_section`、`command`、`cli_command`、`skill`、`services.settings`、`host_settings`、`on_cleanup`），且 SDK 钩子仍受同样超时约束 | 读 SDK 源码 + 实跑 | 退回 legacy `register(ctx)` |
| 21 | `ctx.in_delegated_child()` / `fork_origin` 在子代理中的取值；子代理会话的 `project_id` | 实跑 | 子代理一律不激活 |
| 22 | `hermes plugins remove` 在 gateway 运行时的拒绝行为与 `--force` | 实跑 | 卸载验收写「先停后卸」 |
| 23 | SDK `ContinueTurn` / `AddContext` 的构造签名与 SDK 钩子超时语义（与 legacy 一致） | 读 `hermes_sdk` 源码 + 实跑 | 退回 legacy，或只用 legacy 写 v0.1 |
| 24 | `changed_paths` 覆盖范围：删除文件、未跟踪文件、目录级变更 | 实跑记录 | 文档写清覆盖范围，不承诺全工作区 |
| 25 | 输出有界采集防死锁：测试打 100 MB 日志不卡死、超时仍能杀组、内存不涨 | 实跑 | 调整缓冲/排空策略 |
| 26 | 并发：两个会话同时触发 `pre_verify` 时信号量与结果隔离 | 实跑 | 全局并发降到 1 |
| 27 | SDK 事件语义等价：`turn.before_start` 与 legacy `pre_llm_call` 的触发频率/时机（工具循环、重试、压缩后是否一致）；`turn.before_verify` 与 `pre_verify` 是否同一闸门 | 读 SDK 源码 + 打日志实跑 | 两种壳只保留语义已验证的那个，或调整映射 |
| 28 | 钩子线程里 `ctx.post_message` / SDK `ctx.session.post` 是否可用（当轮可见提示的退路） | 实跑 | 退路：`continue` 让模型注明未验证；再不行只写诊断并在文档说明 |
| 29 | 正常删除文件：`changed_paths` 含已删除文件 → 记 absent 不降级；权限错误 → `not_run` | 单测 + 实跑 | 调整 absent 判定 |
| 30 | 正常退出后的同组残留进程（含 setsid 逃逸的已知盲区） | 实跑 | 文档写明边界 |
| 31 | Windows：返回 `platform_unsupported` 且不启动子进程（Job Object 属 M4，不在 v0.1 准入） | 实跑（如有环境）/ 代码审查 | 明确 v0.1 不支持 |
| 32 | M0 实验隔离：临时 `HERMES_HOME` + 临时 Profile + 临时项目，不碰真实环境 | 流程检查 | 补齐隔离脚本再跑 |

**M0「只读」定义**：对用户真实环境（真实 Profile、真实仓库、真实配置）只读——不安装/卸载/改配置到真实环境；凡需 install/remove/跑钩子/并发/卸载的实验，一律在临时 `HERMES_HOME` 与临时测试项目里做，结束后删除临时目录。
