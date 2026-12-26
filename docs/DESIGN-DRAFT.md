> **历史设计稿说明（v1.26）**：本文件记录项目早期（v1.26）的完整平台化设计探索、接口调研与设计决策依据，已被 v2.0 轻量基线（`docs/PLAN.md`）取代；当前实现见 `plugin/` 与 `docs/DESIGN.md`。文中部分接口/方案最终未采用，保留本文件用于说明「为什么没有采用复杂状态机、自定义测试执行器与数据库绑定」。

# hermes-code-agent 设计草稿（M0 后定稿）

> 状态：调研阶段草稿（已按 Hermes v1.1.1 复核，对应 PLAN v1.26）。只写实现层细节；产品定位、约束、里程碑、验收口径见 `docs/PLAN.md` v1.26。M0 核实后本文才定稿。

## 1. 模块

| 模块 | 职责 |
|---|---|
| `plugin.yaml` | manifest v2 清单 |
| `__init__.py` | 优先用 **`hermes_sdk`**：`plugin = Plugin()`，`@plugin.on(turn.before_start)` / `@plugin.on(turn.before_verify)`、`@plugin.system_prompt_section(...)`、`@plugin.command(...)`、`@plugin.cli_command(...)`、`@plugin.skill(...)`、`@plugin.setup`（`ctx.on_cleanup` 收尾）；旧 `register(ctx)` 写法作退路。持有进程内状态 |
| `api_sdk.py` / `api_legacy.py` | 两个**薄适配层**（SDK 优先、legacy 退路），把 host 接口映射到同一套内部核心；业务逻辑只写一份 |
| `project_binding.py` | 例外 E-1 的唯一落点：会话→`project_id`（`open_persistence_reader`）与 `project_id`→`primary_path`（只读 sqlite），列/版本探测，失败即 `None` |
| `activation.py` | 生效判定 + 缓存与主动失效（调用 `project_binding`） |
| `workflow.py` | 系统提示段 + `pre_llm_call` 每轮提醒与任务状态提示 |
| `verifier.py` | **M2 纯产出层**：命令解析/校验、argv 执行、超时/进程组清理、存在性快照指纹、滚动尾有界输出、状态机 → 返回 `Outcome`；**不产生 hook 指令、不发通知、不重试** |
| `closer.py` | **M3 策略层**：注册 `pre_verify`，把 `Outcome` 映射为 `continue`/当轮通知/`None`，轮数控制与退路 |
| `advisor.py` | 配置体检（只读） |
| `cli.py` | `hermes code-agent status` 与 `/code-agent status` |
| `skill/SKILL.md` | 规则集（单一来源） |

v0.1 **不注册** `post_tool_call`、`pre_tool_call`、`transform_tool_result`。

### SDK ↔ legacy 适配映射（一份核心，两种壳）

| 功能 | SDK（首选） | legacy（退路） | 统一内部行为 |
|---|---|---|---|
| 收尾验证 | `@plugin.on(turn.before_verify)`，返回 `ContinueTurn` 或 `None` | `pre_verify` 返回 `{"action":"continue","message":...}` 或 `None` | `core.verify(session_id, attempt, changed_paths)`（`coding` 仅记录为诊断参考，不作门控——F-04） |
| 每轮注入 | `@plugin.on(turn.before_start)` 返回 `AddContext` | `pre_llm_call` 返回 `{"context":...}` | `core.reminder_text(...)` |
| 系统提示段 | `@plugin.system_prompt_section(id, renderer)` | `ctx.register_system_prompt_section(id, renderer)` | `core.prompt_section(session_info)` |
| 斜杠命令 | `@plugin.command("code-agent")` | `ctx.register_command(...)` | `core.status_text(...)` |
| CLI 子命令 | `@plugin.cli_command("code-agent status")` | `ctx.register_cli_command(...)` | `core.cli_status(...)` |
| 捆绑技能 | `@plugin.skill(name, path)` | `ctx.register_skill(name, path)` | 同一 `skill/SKILL.md` |
| 设置读取 | `services.settings.get(key, default)` | `ctx.get_config(key, default)` | `core.setting(key)` |
| 卸载清理 | `@plugin.setup` 的 `ctx.on_cleanup(...)` | `ctx.on_unload(...)` | `core.shutdown()` |

（具体签名/返回结构以 M0 对照 v1.1.1 SDK 源码与实测为准；`ContinueTurn` 的构造参数在 M0 确认。）

> **卸载两阶段（v1.23，M0 #22）**：`T0` `plugins remove` 成功仅删磁盘组件（目录/元数据/配置）；运行中 gateway 内旧模块与已接线钩子仍在，`on_unload` 不触发。`T1` 经 `disable`（触发 gateway `reload-plugins`）、显式 reload 或 gateway 重启后才执行 `on_unload`，此时才算「运行组件零残留」。本设计所有「卸载清理」验收在 T1 检查；`core.shutdown()`/`on_unload` 负责停止自有回收线程与释放进程内状态。**T1 零残留不能只凭 `on_unload` 被调用认定**：还须核对线程/子进程已回收、待回收 leader 的最终 `state`；若 `on_unload` 时仍有 `pending` leader → 记 `leader_reap_on_unload_unresolved`（已知边界，不得宣称零残留）。**`abandoned` 不等于已回收**（`abandoned(capacity|timeout)` 只是停止跟踪）：T1 查到 `abandoned` 必须另有独立证据证明进程不存在且无遗留 zombie，否则计为未解决的回收问题；只有 `reaped` 与 `lost(reaped_elsewhere)`（ECHILD）可视为已回收/无 zombie。独立证据防 PID 复用：比对原进程身份（`pid` + `/proc/<pid>/stat` 的 `starttime`，可加 `pgid`；`starttime` 在 Popen 成功后记录），并扫描整个进程组（`pgrp == 原 pgid` 且 `state != Z`）确认无其他成员残留；只查 leader 不存在不足以判全组无残留。

## 2. activation.py

- `resolve(session_id)` → `ActivationResult(active, project_id, primary_path, reason)`。
- 读取：
  1. `persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(sid).as_session_row()["project_id"]`；
  2. `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` 查 `SELECT primary_path FROM projects WHERE id=? AND archived=0`；
  3. `Path(p).resolve()` 后必须是目录。
- 缓存：`session_id → (expires_at, result)`，TTL 10 s + LRU 256；`pre_llm_call` 每次复核并失效（`project_id` 变了、项目归档、目录消失 → 立即失效）。
- `resolve_command(project_id, slug, primary_path)`：`autotest_commands` 是 dict，键允许 `project_id`、项目 `slug`、主目录绝对路径；按 **id → slug → 路径** 顺序检查。返回三态：`FOUND(argv, key)`（首个命中的键且值有效）、`ABSENT`（三个键都不存在 → `skipped(no_command)`）、`INVALID(key, reason)`（**高优先级键存在但值无效**：空列表/非 `list[str]`/含非字符串项 → 不得回退低优先级键，直接 `not_run(config_invalid)`）。诊断输出命中键、可执行文件名与脱敏后的参数摘要（不完整回显可能含敏感信息的 argv）。
- 任何异常 → `active=False` 并记 debug；不抛出。
- **E-1 审批门控**：第 1/2 步读取项目绑定数据属于例外 E-1（**待批准**）；未获批准前仅允许在 M0 临时环境做只读可行性验证，不得进入正式实现；`open_persistence_reader`/`sqlite3` 只读失败一律 `active=False`（不激活），不影响宿主。
- 子代理：若子会话 `project_id` 为空 → `active=False`（M0 确认是否存在可核实的继承字段）。

## 3. workflow.py

- `ctx.register_system_prompt_section("hermes-code-agent", render)`：`render(session_info)` 返回纪律摘要（≤ 限制字数，来自 `SKILL.md`）；冻结于新会话。
- `pre_llm_call(session_id, user_message, is_first_turn, platform, …)`：
  1. 复核激活（§2）；
  2. 激活且 `workflow_enabled` 且非 `off` → 返回 `{"context": "<一行提醒 + 任务状态文件路径提示>"}`；否则 `None`；
  3. 激活首次进入且全局 `checkpoints.enabled=false` → `ctx.post_message` 提示一次（每会话一次，内存去重）。
- 任务状态提示：仅提示模型按规则集维护 `.hermes/code-agent/{current-task.md,decisions.md,verification.md}`；插件不写这些文件。

## 4. verifier.py（同步验证）

```
# ===== M2: verifier（纯产出：不形成 hook 指令、不发通知、不重试） =====
def execute_verification(session_id, project_id, slug, primary_path, attempt, changed_paths, lease) -> Outcome:
  # F-04: coding（宿主工作区识别）不参与门控，仅由调用方记录为诊断参考
  # F-05: 项目单飞锁由 M3 closer 在回调入口获取并在 finally 释放；M2 只断言 lease 有效，不自己拿锁
  # 异常边界覆盖整个函数：任何内部异常都转 Outcome，不外抛
  assert lease.held and lease.project_id == project_id
  tmp = None
  try:
    hook_timeout = read_config("plugins.hook_callback_timeout", default=30)
    budget = min(timeout_seconds, hook_timeout - 5)
    if budget <= 0: return Outcome("not_run", "budget_insufficient")   # hook_callback_timeout<=5s 等
    deadline = now() + budget
    match = resolve_command(project_id, slug, primary_path)   # OK | ABSENT | INVALID
    if match.kind == ABSENT:  return Outcome("skipped", "no_command")
    if match.kind == INVALID: return Outcome("not_run", "config_invalid", detail=match.reason)
    if backend != local:      return Outcome("not_run", "backend_unsupported")
    if platform != POSIX:     return Outcome("not_run", "platform_unsupported")
    try:
      snap1 = fingerprint(project_id, changed_paths, budget=2s)
      if snap1 is UNAVAILABLE: return Outcome("not_run", "fingerprint_unavailable")
      tmp = make_run_tmp()                     # 临时 HOME + TMPDIR
      handle = RunHandle()                     # pid/pgid 在 Popen 成功瞬间写入 handle，不依赖返回值
      res = None
      try:
        res = run_argv(match.argv, cwd=primary_path, deadline=deadline, env=minimal_env(tmp), handle=handle)
        # run_argv 顶层自带 try/except：Popen 启动失败 → res.spawn_error=True；其它内部异常 → res.internal_error=True（不外抛）
      finally:
        # 即使 run_argv 在返回前抛错（res 仍为 None），也照样回收已启动的子进程并处理临时目录：
        reap = safe_reap(handle)       # handle.pid is None → Reap(incomplete=False)；reap_group 异常/超时 → Reap(incomplete=True, error=...)
        safe_finish_tmp(tmp, reap)     # 内部包住 finish_run_tmp：rmtree/登记抛错只记 tmp_cleanup_failed + 登记重试
        tmp = None
      if res is None or res.internal_error:
        return Outcome("not_run", "internal_error", cleanup_incomplete=reap.incomplete)
      try:
        snap2 = fingerprint(project_id, changed_paths, budget=2s)
      except Exception:
        log_exception(); snap2 = UNAVAILABLE
      # 判定优先级（高 → 低）：fail(spawn_error) > timeout > not_run(fingerprint_unavailable)
      #   > stale > fail(non_zero) > not_run(cleanup_incomplete) > pass
      if res.spawn_error:
        return Outcome("fail", "spawn_error", rc=None, summary=res.summary,
                       cleanup_incomplete=reap.incomplete, fingerprint_unavailable=(snap2 is UNAVAILABLE))
      if res.timed_out:
        return Outcome("timeout", "timeout", note_changed=(snap2 is not UNAVAILABLE and snap2 != snap1),
                       cleanup_incomplete=reap.incomplete)
      if snap2 is UNAVAILABLE: return Outcome("not_run", "fingerprint_unavailable", cleanup_incomplete=reap.incomplete)
      if snap2 != snap1:       return Outcome("stale", "fingerprint_changed", cleanup_incomplete=reap.incomplete)
      if res.returncode != 0:  return Outcome("fail", "non_zero", rc=res.returncode, summary=res.summary,
                                             cleanup_incomplete=reap.incomplete)
      if reap.incomplete:      return Outcome("not_run", "cleanup_incomplete")
      return Outcome("pass", "exit_0", rc=0, summary=res.summary)
    finally:
      if tmp is not None:                      # 异常兜底：与正常路径同一套安全封装（登记/诊断/重试一致）
        safe_finish_tmp(tmp, Reap(incomplete=True, error="aborted"))
  except Exception:
    log_exception(); return Outcome("not_run", "internal_error")

# ===== M3: closer（唯一产生 hook 返回/当轮通知/重试策略的地方） =====
def on_pre_verify(session_id, coding, attempt, changed_paths, ...):
  try:
    # F-04: coding 不再作为门控；只记录 diag.coding 供诊断
    if not active or not autotest_enabled:
      record_skipped("not_active_or_disabled"); return None
    if attempt > max_repair_rounds:
      record_skipped("attempt_exhausted"); return None
    lease = try_acquire_project_lock(project_id)   # 整个回调的单飞锁（入口拿，finally 放）
    if lease is None:
      out = Outcome("not_run", "busy"); record(out); return notify_unverified(out)
    try:
      out = execute_verification(..., lease=lease)  # M2；M2 自身不会返回 continue/通知
      record(out)                              # 进程内最近结果（重启不保证可查）
    finally:
      release_project_lock(lease)              # 只在 M2 返回且其内部清理全部完成后释放（滞留回调持有锁不放）
    if out.status in ("skipped", "pass"): return None
    if out.status == "fail":                 # spawn_error / non_zero
      return continue_msg(out.continue_message())
    if out.status == "timeout":
      return continue_msg("自动测试超时（>Ns）" + ("（且期间被监控文件有变化）" if out.note_changed else "")
                          + "，请用 terminal 跑完整测试并修复后结束。")
    # stale / not_run：当轮可见
    return notify_unverified(out)            # post_message → 退路 continue（不扣修复轮次）→ 只写诊断；返回 None
  except Exception:
    # 兜底：每一段各自包 try，处理器自身绝不再抛
    try: log_exception()
    except Exception: pass
    try: safe_cleanup()
    except Exception: pass
    try: return not_run_and_notify("internal_error")
    except Exception: return None
```

**F-05（钩子超时 ≠ 回调被终止，硬约束）**：Hermes 对 `pre_verify` 超时只是放弃等待并 fail-open（worker 不 join、不取消）；被放弃的回调线程可能继续跑完。因此：① 子进程生命周期只由插件自己的 `deadline`（`min(timeout_seconds, hook_callback_timeout − 5 s)`，`hook_callback_timeout` 读自配置）与 `safe_reap` 管理，**绝不指望宿主超时替我们清理**；② **项目单飞锁由 M3 `closer` 在回调入口获取、`finally` 释放，覆盖整个回调**（解析 → M2 执行 → 回收 → 临时目录）；M2 只接收 `lease` 并断言，不自己拿锁；若上一回调被放弃后仍在运行，新回调拿不到锁 → `not_run(busy)`；**若 `hook_callback_timeout − 5 s ≤ 0` → 不启动子进程，`not_run(budget_insufficient)`**；③ 回调超时后才完成的工作只由插件自己的有界回收（`LeaderRecord` 线程）处理。M0 R-09 实测见 `docs/m0/REPORT-02-PREVERIFY.md`。

**当轮可见提示**：`stale`/`not_run` 时调用 `ctx.post_message`（SDK：`ctx.session.post`）发一条短提示「自动验证未完成（原因：…），本次未验证」；`/code-agent status` 显示最近结果与原因；状态只在当前插件进程内保留（重启不保证可查）。`post_message` 在钩子线程不可用时按 PLAN §6 退路处理。

**异常边界（完整闭环）**：

- `Popen`/`exec` 失败（可执行文件不存在、权限、cwd 无效等）是预期的 `fail(spawn_error)`，不是内部异常；`run_argv` 捕获后正常返回结果，钩子按 `continue` 回灌。
- 输出采集线程异常只记日志，继续排空管道与执行超时/回收；若因此无法得到可信退出码或摘要，最终状态降级为 `not_run(internal_error)`，不得判 `pass`。
- **PGID 有效性的前提（不变量，硬性）**：**只有 `safe_reap()` 有权回收 leader**。`run_argv()` **禁止**调用 `Popen.wait()` / `Popen.poll()` / `Popen.communicate()` / `os.waitpid()` 等任何会回收 leader 的等待方式；它只能：① 用 `os.waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 探测 leader 是否已退出（**不回收**，leader 保持 zombie）；② 从已合流的管道读输出。这样任何时刻进入 `safe_reap()`，leader 要么仍在运行、要么是未回收的 zombie——两者都让 PID/PGID 保持已分配，**首次 `killpg(pgid, SIGKILL)` 前 PGID 不可能被复用**（这正是 `WNOWAIT` 窗口要保护的前提）。若平台没有 `waitid` → 该平台视为不支持自动验证（`not_run(platform_unsupported)`），**不得**退回「先 wait 再 killpg」。静态检查（M2 验收）禁止 `verifier`/`run_argv` 模块出现 `.wait(`、`.poll(`、`.communicate(`、`waitpid(`。
- `safe_reap(handle)` 内部包住 `reap_group()` 并读取 `RunHandle`（**不读 `res`**，因为 `res` 可能尚未赋值）；**执行顺序以上面「唯一规范清理顺序」为准**（killpg → waitid 观察/再 killpg 循环 → 最后 waitpid → 之后不再 killpg）。**终止语义写死**：只要 `pid` 存在——**不管子进程已退出、仍在运行、已退出未回收（zombie 且同组有子进程），还是 `run_argv` 中途抛错**——都必须**主动 SIGKILL 整个进程组**，不允许只等待/回收已退出进程而留下仍在运行的测试进程；总预算 ≤2 s。自身失败或超时**不得外抛**，只返回 `Reap(incomplete=True, error=...)` 并记诊断——**不会落到最外层变成 `internal_error`**；映射保持：spawn_error → `fail(spawn_error, cleanup_incomplete=True)`；timeout → `timeout(cleanup_incomplete=True)`；正常退出 → `not_run(cleanup_incomplete)`（绝不 `pass`）；`cleanup_incomplete=True` 时临时目录一律不删并登记重试。
- `safe_finish_tmp()` 内部包住 `finish_run_tmp()`，正常路径与最外层异常兜底路径都只走它：`rmtree`/登记抛错只记 `tmp_cleanup_failed` 并（若目录仍在）登记待清理，**绝不外抛、绝不把已有的 `pass` 改成 `not_run(internal_error)`**。
- `fingerprint()` 两次调用各自的异常/超时/不可用都归 `not_run(fingerprint_unavailable)`；`post_message`/`ctx.session.post` 异常只记日志，走 PLAN §6 退路（当轮 `continue` 让模型注明未验证；再不行只在诊断可见，绝不抛出）。
- 整个钩子最外层 `except Exception` 捕获所有漏网异常，且**处理器内每步各自 `try/except`**：`log_exception()`、`safe_cleanup()`（尽力回收进程/线程/临时 HOME）、`not_run_and_notify()` 每一步再抛都只吞掉并继续下一步，最坏只 `return None`，**绝不向 Hermes 冒泡**。异常分类、**处理器自身故障**与注入测试列为 M0 #33。
- `not_run_and_notify(reason)`：先写入进程内最近验证状态 `not_run(reason)`，再尝试当轮 `post_message`；提示失败时若 `attempt <= max_repair_rounds` 且本会话未提示过，返回一条 `continue` 让模型注明未验证（不增加修复轮数）；再不行只写诊断。

要点：

- **命令**：`autotest_commands` 键为 `project_id` / `slug` / 主目录路径 → argv 列表（如 `["pytest","-q"]`），匹配规则见下；`subprocess.Popen(cmd, shell=False, ...)`，不经 shell；拒绝空列表/non-str 项。
- **预算**：**整个回调**有 deadline = `min(timeout_seconds, hook_budget − 5)`（默认钩子 30 s → ≤25 s）；其中指纹每次 ≤2 s、回收/读线程 join ≤2 s，测试命令用剩余时间；`changed_paths` ≤200 条、单路径 ≤4096 字符。M0 实测钩子阻塞安全性。
- **终端后端**：SDK `services.host_settings.get("terminal.backend")` 公开只读（白名单允许项）；legacy 退路 `hermes config get terminal.backend`。
- **环境**：最小白名单 `PATH`、`LANG`、`LC_ALL`、`VIRTUAL_ENV`；每次验证创建**临时 `HOME` 与 `TMPDIR`** 只传给子进程（不继承宿主 `HOME`、`PYTHONPATH`、`PYTHONHOME`、`LD_PRELOAD`/`LD_LIBRARY_PATH` 等，避免引入额外模块或泄露宿主凭据）；`PATH` 仍决定同名可执行文件，启动前用 `shutil.which` 解析 `argv[0]` 并在诊断记录；按名称剔除 `*_API_KEY`/`*_TOKEN`/`*_SECRET` 只是最小化暴露，**不是完整凭据隔离**（可能遗漏其他敏感变量）。子进程不是沙箱：可读项目文件、写项目外文件、访问网络、执行项目代码。
- **进程（平台分支写死）**：**POSIX（v0.1 支持）**：`start_new_session=True` 创建新会话/新进程组。**唯一规范清理顺序（`safe_reap(handle)`，全文档只此一套，其它段落不得另写顺序）**：
  1. `handle.pid is None` → `Reap(incomplete=False)`，返回；
  2. `os.killpg(pgid, SIGKILL)`（此时 leader 要么在跑、要么是未回收 zombie，PGID 不可能被复用——见 PGID 不变量）；
  3. 循环（总预算 ≤2 s）：`os.waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 观察 leader 是否退出（**不回收**）；同时探测「同组是否还有**非 zombie** 成员」——**不得用 `killpg(pgid, 0)` 作为清空判据**（未回收 zombie leader 会让它恒成功）。探测按平台：**Linux** 扫 `/proc/[0-9]*/stat` 判 `pgrp == pgid && state != 'Z'`（**解析必须稳健**：`comm` 可含空格与右括号 → 用**最后一个 `')'`** 之后的第一字段取 `state`，再按位置取后续字段；**`ENOENT`（进程刚退出）跳过**；**`PermissionError`/内容无法解析 = 无法判断该 PID 是否在目标组 → 保守视为「探测不确定」，不得跳过当作「无成员」**：记 `member_probe_inconclusive` 并继续循环/重试，到预算仍未消除 → `incomplete=True`）；**macOS** 用 `ps -o pid,stat= -g <pgid>`（或 libproc）同口径。**没有「无证据的完成」**：探测能力缺失属**平台前置检查**（见下），在启动子进程前就判 `platform_unsupported`；运行中探测瞬时失败（异常）→ `incomplete=True(reason="member_probe_error")`，**不得当作清空**、不得进宽限期假装完成。探测到非 zombie 成员 → 再次 `killpg(pgid, SIGKILL)` 并继续循环；**任何一次探测不确定（`PermissionError`/解析失败）都不能得出「已清空」**；直到「leader 已退出 且 探测确定无非 zombie 成员」或预算到点；
  4. 仅在 3 满足后：`os.waitpid(pid, WNOHANG)` 回收 leader。**预算到点/leader 未退出的情形写死**：`waitpid(WNOHANG)` 可能返回 0（leader 仍存活，例如 D 状态不响应 SIGKILL）——此时 `leader_unreaped=True`、`incomplete=True`，把 pid/pgid 登记到进程内「**待回收 leader 列表**」，并**启动一个有界后台回收线程**（daemon，单例，按 200 ms 间隔调用下面同一个 `try_reap()`，最长 60 s；**跟踪上限 4**；`on_cleanup`/`on_unload` 置停止标志、先做最后一次 `try_reap()`、`join(≤1 s)`；每次验证结束与卸载也做一次机会性 `try_reap()`）。**并发协调（唯一入口 + 互斥）**：每个待回收 leader 是一条记录 `LeaderRecord{pid, pgid, state: pending|reaped|lost|abandoned, reason}`；**所有入口（后台线程、验证结束、`on_cleanup`/`on_unload`）只能通过同一个 `try_reap(rec)`**，它在全局 `threading.Lock` 下：① `rec.state != pending` → 直接返回（幂等，不重复处理）；② `os.waitpid(pid, WNOHANG)`：返回 `pid` → `state=reaped`、移出列表；返回 `0` → 仍 `pending`；抛 `ChildProcessError`（ECHILD，已被别处回收）→ `state=lost(reason="reaped_elsewhere")`（**不算失败、绝不计为 zombie 残留**）；其他异常 → `pending` 并记诊断。**同样的 `ChildProcessError` 在机会性重试与线程里都按 `lost` 处理**，不会把已回收 leader 误记为清理失败。**容量超限（4）语义**：新记录标记 `tracking=deferred`（不丢弃、不标 reaped），槽位空出后线程按 FIFO 接上；一直无空位且到 60 s → `state=abandoned(reason="capacity")` 并记日志。**最终回收保证写实（改准确）**：只在**插件进程存活期间**有保证（后台线程 ≤60 s + 机会性重试）；**`on_unload`/`on_cleanup` 提前停止线程时若仍有 `pending` 记录，leader 之后退出可能在宿主进程存活期间留下 zombie——这不止发生在 60 s 之后，属已知边界**：卸载时做最后一次 `try_reap()`（≤1 s 有界，不无限等待），仍未回收则记 `leader_reap_on_unload_unresolved`（带 pid、pgid）并在诊断里可见；文档与 README 如实写明「提前卸载/禁用可能遗留 zombie，需重启宿主进程由内核清理」。超过 60 s 仍未退出 → `abandoned(reason="timeout")` 并记 `leader_reap_abandoned`。**永不阻塞钩子、永不无限运行后台线程**；`leader_unreaped=True` 时临时目录不删并登记重试，正常退出路径不得判 `pass`（→ `not_run(cleanup_incomplete)`），超时路径保留 `timeout(cleanup_incomplete=True)`；**`incomplete` 与「已回收」严格区分**：只有 `waitpid` 真的返回了该 pid 才算 `reaped`；
  5. **`waitpid` 回收 leader 之后绝不再调用任何 `killpg`**（此时 PGID 才可能被复用）；
  6. 预算用尽仍有存活成员、`leader_unreaped`、探测异常或任一步异常 → `Reap(incomplete=True, error=...)`，不抛异常。**`killpg(pgid, 0)` 只可用于「组是否存在」的旁证，不得作为循环退出条件**（zombie leader 会让它恒成功）。

  **平台前置检查（启动子进程之前做，三项全过才允许自动验证）**：① `os.waitid` 可用；② 非 zombie 成员探测可用（Linux：`/proc` 可读并能解析 `stat`；macOS：`ps`/libproc 可用）；③ `os.killpg` 可用。任一项不满足 → `not_run(platform_unsupported)`，**不启动子进程**，不退回「先 wait 再 killpg」或 best-effort。`on_cleanup`/`on_unload` 对仍在跑的子进程走同一 `safe_reap()` 序列。**边界**：自行 `setsid()` 逃出新会话的后代无法追踪（不在保证范围，不做 cgroup 级保证，文档写明；验收硬要求只覆盖**原进程组内**无残留）。**Windows（v0.1 不支持自动验证）**：直接 `not_run(platform_unsupported)`，不启动子进程；Job Object 进程树回收列入 M4。
- **Popen 对象生命周期（不变量的一部分）**：`RunHandle` 同时持有 `popen` 强引用（`handle.popen = proc`），**直到 `safe_reap()` 完成 `waitpid` 之后才释放**——防止 `Popen.__del__` 在 leader 未回收时把对象放进 `subprocess._active`，被之后任一新 `Popen` 的 `_cleanup()` 间接 `waitpid` 回收（静态扫描查不到）。`safe_reap` 回收 leader 后把 `proc.returncode` 回填为观察到的退出码，避免析构再等。**兜底**：若 M0 #47 实测发现 CPython 仍会提前回收（例如构造方式绕过），则改用 `os.posix_spawn`/`os.fork`+`os.pipe` 不经 `Popen`（M2 实现时二选一，以实测为准）。
- **输出采集（有界头 + 有界滚动尾）**：不用无界 `communicate()`。`Popen(..., stdout=PIPE, stderr=STDOUT)` 把 stdout/stderr 合流成**单一有序管道**。采集器维护两个有界缓冲：**头部缓冲**（前 10 行，按字节上限 64 KB，超出即停写）；**尾部环形缓冲**（`collections.deque` 按行保存，始终保留**最近 30 行**、总字节上限 64 KB；每行先截到 8 KB 再入队；超限丢最旧行）。256 KB 合计预算包含两者 + 当前行拼接缓冲 + 脱敏 carry-over(≤256 B)；超过 256 KB 的中间输出**继续从管道读出并丢弃**（排空防死锁），但**尾部缓冲从整个执行过程持续更新**，所以最终「尾 30 行」是程序真正的最后 30 行；最终摘要 = 头部 10 行 + `… truncated …` + 滚动尾 30 行（未超限则全部）。采集线程异常只记日志，不跳过超时杀进程；内存里永不保留完整输出。**脱敏**：在最终保留的 head/tail 摘要上统一执行 `redact_sensitive_text`（不在每个读取块上各自脱敏），读取时保留跨块 carry-over（如 256 字节）用于跨读取块匹配；跨截断边界被切开的值无法保证完整匹配，属尽力而为，不夸大。
- **临时目录生命周期（HOME/TMPDIR）**：`run_tmp = tempfile.mkdtemp(prefix="hermes-code-agent-...")`，内含 `home/` 与 `tmp/`；仅通过 `env` 传给本次子进程。`finish_run_tmp(tmp, reap)`：**回收完整** → `shutil.rmtree`；**回收不完整**（可能仍有子进程用着）→ 本次**不删**；**无论回收是否完整，只要目录仍存在（rmtree 抛错/未删）就把它登记到进程内「待清理临时目录」列表**。之后每次验证结束与 `on_cleanup`/`on_unload` 时重试删除（先确认该路径下无本插件登记的子进程；不完整场景需等其退出后再删）。删除/登记失败只记 `tmp_cleanup_failed` 诊断（**不**把 `pass` 改成 `fail`）；登记列表随进程退出丢失（极端崩溃残留交给系统临时目录，文档写明 best-effort）。
- **并发**：进程内全局信号量上限 2 个验证子进程、同一项目 1 个；拿不到许可 → 本次 `not_run`（`busy`）。
- **命令匹配规则**（PLAN 与本文一致）：`autotest_commands` 键可为 `project_id`、项目 `slug`（DB 唯一）或主目录绝对路径；按 **id → slug → 路径** 顺序检查；路径比较前 `resolve()` + `normpath`（Windows 再 `normcase` 忽略大小写，分隔符统一为 `/` 再比）；值必须是非空 `list[str]` 且每项为字符串。**高优先级键存在但值无效时禁止回退低优先级键** → `not_run(config_invalid)`（不执行任何命令，诊断与当轮提示）；只有键不存在才继续下一优先级。多个键同时命中时用优先级高的并**告警被遮蔽的键**；项目迁移后路径键失配 → 诊断显示「未命中任何键」并提示重新绑定。诊断只显示命中键、可执行文件名/解析路径与参数数量或脱敏摘要，不完整回显可能含敏感信息的 argv。
- **指纹**：`changed_paths`（`pre_verify` 传入）+ 项目根清单文件（`pyproject.toml`、`package.json`、`pytest.ini`、`tox.ini`、`setup.cfg`、`go.mod`、`Cargo.toml`）。**能力边界**：`pass` 只表示「退出码 0 + 被监控集合前后一致」，不表示整个工作区无外部修改；不是安全沙箱，有 TOCTOU 理论窗口（检查后读取前被替换），只做尽力而为的完整性校验。
  - **存在性 + 内容**：快照是 `path -> {present: bool, sha256?: str}`；监控集合中每个候选路径都写入快照，不存在记 `absent`（固定测试配置清单即使缺失也记录 `absent`）。测试期间新增/删除文件或配置（`absent ↔ present`）属于快照变化 → `stale`；`changed_paths` 中测试前后均不存在的已删除文件正常记 `absent`、不降级。
  - **路径安全**：每项 `resolve()` 后必须 `relative_to(project_root.resolve())`（Windows `os.path.normcase` 归一化比较），拒绝 `../` 穿越与指向项目外的符号链接。权限等读取错误才 `not_run`。
  - **完整性**：改动文件做内容 `sha256`（不只看 `mtime_ns,size`：改回相同大小或还原时间戳也能发现）；项目清单文件同样哈希；总读取预算默认 8 MB，超预算 → `not_run`。
  - 返回 `None`/`UNAVAILABLE` 表示读不到/不安全，按 `not_run(fingerprint_unavailable)` 处理（绝不当作 `pass`）。
- **状态**：执行状态 `queued/running/completed`（同步执行下只在内部瞬时存在）；验证结果 `pass/fail/timeout/stale/not_run`（`fail` 子类型 `non_zero`/`spawn_error`）；**`skipped/not_applicable`** 不是验证结果，仅记录未触发原因（`not_active_or_disabled`/`attempt_exhausted`/`no_command`）。判定优先级 `fail(spawn_error) > timeout > not_run(fingerprint_unavailable，仅当 snap2 不可用时) > stale > fail(non_zero) > not_run(cleanup_incomplete) > pass`（与 `execute_verification` 的实现顺序一致，不允许在算完 snap2 后提前返回而覆盖 spawn_error/timeout）；`not_run` 原因：`busy`/`fingerprint_unavailable`/`platform_unsupported`/`backend_unsupported`/`config_invalid`/`internal_error`/`cleanup_incomplete`。`stale`/`not_run` 当轮 `post_message` 提示（或 PLAN §6 退路）+ 诊断可见；不当作通过；只在进程内保留。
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
| `stale` | 测试前后指纹不一致（含配置新增/删除） | 否 | 当轮 `post_message` 标 `stale` + 诊断显示 |
| `not_run` | 本应验证但 busy/非 local 后端/Windows/指纹不可用/配置无效/内部异常/清理不完整 | 否 | 当轮 `post_message` 标未验证与原因（或 M0 退路）+ 诊断显示 |
| `skipped` | 未激活/关闭/轮数耗尽/未配置命令（不需要执行验证；**`coding=false` 不再触发 skipped**，只记诊断参考） | 否 | 只记诊断，不当作未验证、不发未验证提示 |
| `not_run(budget_insufficient)` | `hook_callback_timeout − 5 s ≤ 0` 或可用预算 ≤0（不启动子进程） | 否 | 当轮 `post_message` + 诊断 |

## 5. advisor.py / cli.py

状态只在当前插件进程内保留：Hermes 重启/插件重载后「最近验证结果」清空（不承诺跨重启持久化）。

- 体检项：`checkpoints.enabled`、审批/工具授权、自动压缩开关、`agent.max_verify_nudges`、auto-lint；逐项「当前值 → 建议值 → 可复制命令」，不代改。
- 观测：`last_activation_ms`、`last_pre_llm_ms`、`last_pre_verify_ms`、`last_verify_result`、`last_error_code`（进程内存）。
- `hermes code-agent status`：用 `ctx.register_cli_command(name="code-agent", help="…", setup_fn=_setup, handler_fn=_handler)` 注册 argparse 子树（`code-agent status`）；输出插件版本、`requires_hermes`、各开关、`autotest_commands` 的键与命中键、当前全局体检值。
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

**键名一律单段（不含 `.`）**——F-06：`ctx.get_config()` 把 `a.b` 按 `.` 拆成嵌套读取，而 `validate_config_schema()` 按字面 settings 键匹配；点号键会导致「类型/required 漏报或误报」（见 `docs/m0/REPORT-03-CONFIG-SCHEMA.md`）。仪表为：

```
config_schema:
  workflow_enabled: {type: bool, default: true}
  workflow_level: {type: str, choices: [off, remind, strong], default: remind}
  autotest_enabled: {type: bool, default: true}
  autotest_commands: {type: dict, default: {}}
  autotest_timeout_seconds: {type: int, default: 20}
  autotest_max_repair_rounds: {type: int, default: 2}
  advisor_enabled: {type: bool, default: true}
```

- `autotest_commands` 是**单个 dict 值**（键 `project_id`/`slug`/主目录路径 → argv 列表），不是嵌套插件配置；整个 dict 用 JSON 编辑器编辑。组内字段的 schema 校验不递归（dict 只校验顶层类型），argv 结构由插件启动前自己校验（空列表/non-str → `not_run(config_invalid)`）。
- **`choices` 只是 UI 下拉，不是校验**（实测任意字符串可写入且不警告）；需要校验时插件自行判断非法值（`workflow_level` 不在三值 → `config_invalid`/按默认 + 诊断，裁决见 §4 配置优先级规则）。
- **`secret` 只按 `str` 校验**，不是秘密值保护；凭据仍从环境变量取（如 `plugins.entries.hermes-code-agent.settings` 里不放密钥）。
- `hermes plugins validate` 的 `config schema — shape valid` **只证明清单声明形状合法，不等于当前用户配置值通过校验**；后者只在加载期以 warning 形式出现（`plugins_loader._validate_plugin_config_schema`，不阻断），或由插件自己校验。

## 9. M0 契约核实清单

| # | 假设 | 验证方式 | 不成立时退路 |
|---|---|---|---|
| 1 | `pre_verify` 在钩子里同步阻塞 ≤20 s 安全（worker 槽、超时 30 s fail-open、先到先得） | 读 `plugins_dispatch.py`/`turn_stop_gates.py` + 实跑 | 缩短预算或改「只提示模型自己跑」 |
| 2 | `pre_verify` payload：`session_id`、`coding`、`attempt`（从 0 起）、`changed_paths` | 打日志实跑 | 调整依赖字段 |
| 3 | `open_persistence_reader` 可读会话行 `project_id` | 实跑（**仅技术可行性**） | 备用方案 E-1b：只读 sqlite `state.db` 读会话行——**需单独批准**，M0 只能验证其可行性，不得视为已获授权 |
| 4 | `projects.db`：`archived`、`primary_path` 列 + `PRAGMA` 探测可用 | 实跑 | 调整列探测 |
| 5 | `terminal.backend` 可用 `hermes config get` 读取 | 实跑 | 只读解析 `config.yaml` |
| 6 | `register_system_prompt_section` 渲染函数字段与求值时机 | 读源码 + 实跑 | 明确限制，只靠 `pre_llm_call` |
| 7 | `pre_llm_call` 每轮触发一次、可返回 `context` | 实跑 | 只靠系统提示段 |
| 8 | `ctx.post_message` 可用与去重表现 | 实跑 | 改 `pre_llm_call` 提示 |
| 9 | `ctx.on_unload()` 在 remove/disable 时触发（**#22 实测**：`disable` 经网关 reload 立即触发；无 marker 的 `remove` 不立即触发，待 `reload-plugins`/重启；有 marker 时 remove/disable 被拒——见 REPORT-05） | 实跑 | 回调自检卸载标志 |
| 10 | `register_command` 斜杠命令能拿到 `session_id` | 实跑 | 只保留 CLI 诊断 |
| 11 | `delegate_task` 子会话的 `project_id` 字段情况 | 实跑查库 | 子会话一律不激活 |
| 12 | `config_schema` 离线校验规则（扁平 `a.b` 键、dict 类型） | `hermes plugins validate` | 调整键名 |
| 13 | 安装/卸载基线：install → doctor/validate → remove 残留清单（**已通过**：唯一残留宿主锁 `cache/plugin-update-locks/<id>.lock`，非插件组件；F-07/F-08 见 PLAN §6/§9） | 实跑（`docs/m0/REPORT-04-INSTALL-UNINSTALL.md`） | 更新验收口径 |
| 14 | `register_skill` 在会话中可被模型发现并使用 | 实跑 | 改注入方式 |
| 15 | Hermes 版本兼容矩阵（最低/最高） | CI | 收紧 `requires_hermes` |
| 16 | AGENTS.md 原生注入：目录链、注入时机/顺序、子代理是否继承、cwd≠项目根时的行为（`--in DIR`） | 读 `prompt_builder.py` + 实跑 | 插件在系统提示段补读 `<primary_path>/AGENTS.md` |
| 17 | `project_id` / `slug` 在删项目重加、换 `HERMES_HOME` 后是否稳定 | 实跑 | 配置改以路径为键，诊断提示重绑 |
| 18 | POSIX 同步验证压力测试：正常/超时/多子进程回收/两会话并发/卸载无残留（Windows 不在此项，见 #31） | 实跑 | 缩短默认超时或降级为「只提示模型自己跑」 |
| 19 | 指纹路径安全与存在性：符号链接逃逸、大小写差异、被删/被替换文件、测试配置清单新增/删除（absent↔present） | 单测 + 实跑 | 收紧为拒绝并 `not_run`；存在性变化归 `stale` |
| 20 | `hermes_sdk`（beta）覆盖所需全部面（`pre_verify`→`ContinueTurn`、`pre_llm_call`→`AddContext`、`system_prompt_section`、`command`、`cli_command`、`skill`、`services.settings`、`host_settings`、`on_cleanup`），且 SDK 钩子仍受同样超时约束 | 读 SDK 源码 + 实跑 | 退回 legacy `register(ctx)` |
| 21 | `ctx.in_delegated_child()` / `fork_origin` 在子代理中的取值；子代理会话的 `project_id` | 实跑 | 子代理一律不激活 |
| 22 | `hermes plugins remove` 在 gateway 运行时的拒绝行为与 `--force`（**已通过**：拒绝仅由 `profiles_run_elsewhere/<profile>.json` marker 触发；无 marker 时 remove 成功但 `on_unload` 须待 `reload-plugins`/重启；`disable` 触发 reload+`on_unload`；`--force` 不改 marker——`docs/m0/REPORT-05-GATEWAY-REMOVE.md`） | 实跑（临时 home 内真实 `gateway run`） | 卸载验收写「先停后卸」；记录 `on_unload` 触发条件 |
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
| 33 | 异常边界注入：`Popen` 异常、输出线程异常、`reap_group` 异常/超时、第二次 `fingerprint` 异常、`post_message` 异常 → 钩子不抛异常，按 `fail(spawn_error)`/`not_run(internal_error|fingerprint_unavailable|cleanup_incomplete)` 落地并尝试当轮可见提示 | 故障注入单测 + 实跑 | 缩小自动化范围或先修边界再实现 |
| 34 | POSIX 进程组生命周期：`waitid(WNOWAIT)`/pidfd 可用性、规范清理顺序（killpg → 观察/再杀循环 → 最后 waitpid → 之后不再 killpg）、PGID 复用竞态压力测试、清理超时 ≤2s | 读内核/Python 行为 + 实跑 | 无 `waitid` → `platform_unsupported`（不回退 best-effort、不启动子进程） |
| 35 | 配置优先级与诊断脱敏：高优先级键无效时不回退（`not_run(config_invalid)`）；argv/环境诊断不泄露敏感值 | 单测 + 实跑 | 调整配置解析/诊断 |
| 36 | 输出合流与脱敏：`stderr=STDOUT` 单管道顺序、头 10/尾 30 行同一流、256 KB 合计上限、超限排空防死锁、跨读取块敏感串脱敏 | 单测 + 100 MB 日志实跑 | 调整缓冲/脱敏策略 |
| 37 | `skipped/not_applicable` 与 `not_run` 状态落地及当轮提示：未配置命令不记 `not_run`；busy/platform/backend/fingerprint/config/internal/cleanup 记 `not_run` 并可见 | 实跑 + 日志 | 调整状态机/提示退路 |
| 38 | 判定优先级与实现顺序一致：spawn_error + snap2 不可用 → `fail(spawn_error)`；timeout + snap2 不可用 → `timeout`；normal + snap2 不可用 → `not_run(fingerprint_unavailable)` | 故障注入单测 | 调整判定顺序 |
| 39 | 异常处理器自身故障：`log_exception`/`safe_cleanup`/`not_run_and_notify` 各自抛错 → 钩子仍只返回 `None`、不冒泡 | 故障注入单测 | 修边界后再实现 |
| 40 | 临时 HOME/TMPDIR 生命周期：完整回收即删；回收不完整保留并登记重试；`on_cleanup`/`on_unload` 重试删除；删除失败只记诊断不改 `pass` | 实跑（含模拟删除失败） | 调整为「回收不完整时一律保留至卸载」 |
| 41 | 尾 30 行为真正最后 30 行（100 MB 日志下头部 10 行 + 滚动尾 30 行 + 内存不超 256 KB） | 实跑 + 内存观测 | 缩小行数/字节上限 |
| 42 | M2 全函数异常边界：`now()`/`resolve_command()`/`acquire_slot()`/`fingerprint`/`Popen`/`reap_group`/`rmtree` 抛错 → 一律返回 `Outcome`（不抛给调用方）；`Popen` 启动失败（pid 未赋值）时不得调用 `reap_group`，仍返回 `fail(spawn_error)` | 故障注入单测 | 修边界后再实现 M2 |
| 43 | 临时目录删除失败（回收完整但 rmtree 失败）→ 仍登记待清理列表，下次验证/卸载重试 | 单测（权限/占用模拟） | 改为目录内文件逐个删或交系统临时目录并写明 |
| 44 | **异常真正逃出 `run_argv()`**（monkeypatch 让它 `raise`，`res` 保持 `None`——不是返回 `internal_error` 结果）：`finally` 仍执行、不触发 `UnboundLocalError`、结果为 `not_run(internal_error)`、临时目录登记、兜底路径走同一 `safe_finish_tmp()`；另测「`run_argv` 正常返回 `internal_error` 结果」这一分支作对照，两条路径都要覆盖 | 故障注入单测（两条分支分别断言） | 修边界后再实现 M2 |
| 45 | **异常时子进程仍在运行的终止语义**：`Popen` 成功后让 `run_argv` 抛错（测试进程故意 `sleep 60` 且再起一个子进程）→ `safe_reap` 必须**主动 SIGKILL 整个进程组**（不是只等已退出进程），2 s 内**原进程组内**无存活进程；临时目录不删并登记重试；总耗时 ≤2 s。**能力边界**：自行 `setsid()` 逃出新会话的后代**不在本项保证范围**（本项不要求在测试里构造逃逸进程；文档写明这是已知边界，除非将来引入 cgroup 等更强机制） | 故障注入 + 进程表检查（`ps`/`/proc`，只看原 PGID） | 缩短场景或明确降级并在文档标注 |
| 46 | **leader 已退出但未回收 + 同组子进程仍存活**（`WNOWAIT` 窗口的保护场景）。**观测口径（必须逐条断言，不能只看最终进程消失）**：① `run_argv` 返回后、进入 `safe_reap` 前，用 `os.waitid(P_PID, pid, WEXITED\|WNOHANG\|WNOWAIT)` 确认能观察到 leader 已退出（**跨平台主判据**）；状态观测按平台分支：**Linux** 断言 `/proc/<pid>/stat` 为 `Z`；**macOS** 用 `ps -o stat= -p <pid>` 以 `Z` 开头（无 `/proc`，不得把 Linux 专用断言当 macOS 判据）；② spy/monkeypatch 记录 `safe_reap` 实际调用序列：先 `killpg(SIGKILL)`、再（必要时）`killpg` 复查/再杀、最后 `waitpid(pid)` 返回 pid（证明顺序与规范一致、leader 由 `safe_reap` 回收）；③ 无关**哨兵进程组**全程存活且清理后仍存活（证明无 PGID 复用误杀）；④ 同组子进程消失，且**清理循环的完成判据不使用 `killpg(pgid, 0)`**（测试自身也必须用「非 zombie 成员」探测，否则会复现同一错误）；⑤ 全程 ≤2 s；⑤ 静态扫描 `run_argv` 模块无 `.wait/.poll/.communicate/waitpid` 且持有 `handle.popen` 强引用直到 `safe_reap` 结束 | 故障注入 + 顺序 spy + 进程表/哨兵检查 | 平台无 `waitid` 时判 `platform_unsupported`，不回退「先 wait 再 killpg」 |
| 47 | **Popen 生命周期**：`run_argv` 返回后其 `Popen` 对象被强引用持有；期间另一会话反复创建并销毁新的 `Popen`（并触发 GC）→ 观察 leader 仍为 `Z`/仍在运行、PID 未被提前 `waitpid`（**主判据**：`os.waitid(P_PID, pid, WEXITED|WNOHANG|WNOWAIT)` 仍能观察到且 `proc.returncode is None`；`subprocess._cleanup()` 内部走 `Popen._internal_poll()` 而非公开 `poll()`，**不把 spy `poll()` 当证据**，可 spy `_internal_poll`/`_try_wait` 作辅助）；直到 `safe_reap` 才回收；若发现 CPython 仍提前回收 → 记录并改走 `posix_spawn/fork` 方案 | 隔离实跑 + GC/多 Popen 压测 + 进程状态观测 | 改用 `os.posix_spawn`/`os.fork` 不经 `Popen` |
| 48 | **zombie leader 下的清空判据（两条分支分别断言）**：验证 `killpg(pgid, 0)` 在 leader 未回收（zombie）时仍返回成功（确认不能用它判空）。(a) **探测可用且结果为空** → 循环在预算内结束、`waitpid` 回收 leader、`incomplete=False`；(b) **探测能力不可用** → 启动前的平台前置检查直接返回 `platform_unsupported`、不启动子进程（**不得出现「宽限期后算清理完成」的路径**）；另测运行中探测异常 → `incomplete=True(member_probe_error)` 且临时目录不删 | 隔离实跑（Linux；macOS 若可用） | 明确该平台成员探测能力并写进文档 |
| 49 | **`/proc/<pid>/stat` 解析稳健性**：`comm` 含空格/右括号（如 `(my (weird) proc)`）仍能正确取到 `state`/`pgrp`；`ENOENT`（刚退出）跳过；**`PermissionError`/内容异常 → 判「探测不确定」，不得当作「无成员」**（若无其他可靠证据，到预算 → `incomplete=True`）；不崩溃、不误报 | 单测 + 合成 proc 样本 + 权限模拟 | 改用更稳的解析库/封装并补测 |
| 50 | **待回收 leader 的后台回收线程（5 个场景分别断言）**：(a) 延迟退出：leader 在最后一次显式尝试之后才退出 → 线程按 200 ms `try_reap()` 回收，无残留 zombie；(b) **提前卸载**：登记后 5 s 触发 `on_unload`，leader 第 10 s 才退出 → 卸载时最后一次 `try_reap()` 仍 0 → 记 `leader_reap_on_unload_unresolved`（文档/诊断可见），**断言并记录该已知边界**（不得宣称已回收）；(c) **并发**：线程与机会性重试同时 `try_reap()` 同一 pid 多次 → 只有一次状态转换，`ChildProcessError` 记 `lost(reaped_elsewhere)`、不计失败/zombie；(d) **容量**：同时 5 个 `leader_unreaped` → 第 5 个 `tracking=deferred`，槽位空出后按 FIFO 回收；60 s 无空位 → `abandoned(capacity)` 且不标 reaped；(e) 线程在 `on_unload` ≤1 s 内停止、60 s 超时记 `leader_reap_abandoned`、各记录 `state/reason` 最终可查 | 隔离实跑（延迟退出/D 状态/卸载时机/并发压测/容量） | 缩短或延长有界窗口；把提前卸载边界写进文档与 README |

**M0 完成判定（分类口径，新增）**：**50 项**逐项在报告里标四类之一，不允许「有退路但没结论」；**同一项同时落入 A 与 C 时，以 A 优先判定**（A 失败 → 暂停项目、不进 M1；A 通过后该项不再触发 C 结论，C 只由其余 C 项决定是否砍掉 auto-test）：
- **A 准入必须**（失败 → 停下重审计划，不进 M1）：#1 #2 #12 #13 #32；
- **B 可降级**（按写明退路继续）：SDK 相关 #20 #23 #27、`host_settings` #5、`post_message` #28、备份读取 E-1b #3、子代理 #11 #21、异常/清理细节 #33 #34 #39 #40、**#42（同时是 M2 发布的硬前置：不通过不得发布 M2，但不阻断 M1）**、**#43（不通过按 PLAN §6 写明降级）**、**#44、#45、#46、#47、#48、#49、#50（同 #42，同为 M2 发布硬前置）**；
- **C 决定产品范围**（**仅在 A 判定通过后生效**；失败 → 按 PLAN §11 只发布体检+规则集，不发布 auto-test）：同步阻塞安全 #1/#18、项目绑定 #3/#4、输出与判定 #19/#25/#36/#38；
- **D 仅信息**（记录事实，不阻断）：#8 #10 #14 #17 #24 #31 #37 等。
退出 M0 的条件：A 类全部「已验证」；A 通过后 C 类全部「已验证」或明确决定砍掉 auto-test；B 类每项写明采用哪条退路；报告附 file:line 或实跑证据。**A 与 C 的重叠项（如 #1）按 A 优先**：A 失败即为暂停项目，而不是「砍掉 auto-test 继续开发 M1」。

**M0「只读」定义**：对用户真实环境（真实 Profile、真实仓库、真实配置）只读——不安装/卸载/改配置到真实环境；凡需 install/remove/跑钩子/并发/卸载的实验，一律在临时 `HERMES_HOME` 与临时测试项目里做，结束后删除临时目录。


> 修订：本文已随 PLAN v1.7 同步——M2/M3 拆分为 `execute_verification()`（纯产出）与 `on_pre_verify()`（策略层），新增滚动尾缓冲、临时目录生命周期、判定优先级=实现顺序、异常处理器自身不抛、M0 清单（现 43 项）与 A/B/C/D 完成判定。

> 修订（v1.8）：`execute_verification()` 异常边界覆盖整个函数、`pid is None` 不调用 `reap_group`；`finish_run_tmp` 删除失败也登记重试；M0 计数与 A/C 重叠时 A 优先；`verifier.py`/`closer.py` 职责与版本号同步。

> 修订（v1.9）：`safe_reap()` / `safe_finish_tmp()` 各自消化异常（reap 失败 → `cleanup_incomplete` 且不覆盖 spawn_error/timeout；rmtree 失败只记 `tmp_cleanup_failed`、不改 `pass`）；M0 计数统一为 43 项，#42/#43 明确归 B 类（#42 兼 M2 发布硬前置）。

> 修订（v1.10）：`run_argv` 只通过 `RunHandle` 暴露 `pid/pgid`（Popen 成功即写入），`res=None` 初始化的 `finally` 用 `safe_reap(handle)` + `safe_finish_tmp(tmp, reap)`，返回前抛错也能回收并落 `not_run(internal_error)`；外层兜底改用同一 `safe_finish_tmp()`；M0 44 项。

> 修订（v1.11）：`safe_reap(handle)` 写死终止语义（子进程仍在运行也必须主动 `killpg(SIGKILL)` 整组 + 扫描残留 + 回收，≤2 s，不得只等已退出进程）；M0 #44 明确验证「异常逃出 `run_argv`、`res is None`」分支（与返回 `internal_error` 分支分别断言）；新增 #45 验证异常时子进程仍在运行的整组终止与无残留；M0 45 项。

> 修订（v1.12）：新增硬性不变量「只有 `safe_reap()` 回收 leader」——`run_argv` 禁用 `wait/poll/communicate/waitpid`，仅可用 `waitid(WNOWAIT)` 观察退出，确保首次 `killpg` 前 PGID 不可能被复用（无 `waitid` 的平台判 `platform_unsupported`，不得退回先 wait 再 killpg）；#45 验收范围收窄为「原进程组内无存活」，setsid 逃逸写明不在保证范围；新增 #46 覆盖「leader 已退出未回收 + 同组子进程存活」的 WNOWAIT 窗口与哨兵进程组防误杀；M0 46 项。

> 修订（v1.13）：清理顺序统一为唯一规范序列（killpg → waitid(WNOWAIT) 观察/再 killpg 循环 → 最后 waitpid → 之后绝不再 killpg），删除「无 waitid 退回 best-effort」的冲突表述；新增 `Popen` 生命周期要求（`RunHandle` 强引用 `popen` 直到 `safe_reap` 完成、回填 `returncode`、必要时改 `posix_spawn/fork`）；#46 补齐逐步观测口径（leader 未被提前回收 / 调用顺序 spy / 哨兵存活 / leader 由 safe_reap 回收）；新增 #47；M0 47 项。

> 修订（v1.14）：`safe_reap` 清空判据不再用 `killpg(pgid, 0)`（zombie leader 会使其恒成功），改为「`waitid(WNOWAIT)` 观察 leader + 非 zombie 成员探测（Linux `/proc`、macOS `ps`，不可用退化为 ≤300 ms 宽限期并标注）」，循环结束才 `waitpid`；#46 补 macOS 分支；#47 观测以 `waitid(WNOWAIT)` + `returncode is None` 为主判据（`_cleanup()` 走 `_internal_poll` 而非 `poll()`）；新增 #48（验证 zombie leader 下 `killpg(0)` 行为与新判据）；M0 48 项。

> 修订（v1.15）：探测能力缺失改为**启动前的平台前置检查**（无证据不得算完成，删除「宽限期后不算 incomplete」的路径），运行中探测异常 → `incomplete(member_probe_error)`；预算到点 `waitpid(WNOHANG)` 返回 0 → `leader_unreaped=True`/`incomplete=True` 并登记「待回收 leader 列表」在下次验证结束与 `on_cleanup`/`on_unload` 重试（永不阻塞，`reaped` 与 `incomplete` 严格区分）；Linux `/proc` 解析按最后一个 `')'` 取字段并容忍权限/退出竞争（新增 #49 单测）；#48 拆分「探测可用为空」与「探测不可用」两条分支分别断言；M0 49 项。

> 修订（v1.16）：`/proc` 扫描 `PermissionError`/解析失败改判「探测不确定」（不得跳过当作无成员，无可靠证据到预算 → `incomplete=True`；#49 同步）；待回收 leader 新增**有界后台回收线程**（daemon 单例、200 ms `waitpid(WNOHANG)`、≤60 s、最多 4 个、`on_unload` 置停并 ≤1 s join），明确最终回收保证与放弃边界 `leader_reap_abandoned`（新增 #50）；M0 50 项。

> 修订（v1.17）：待回收 leader 改为 `LeaderRecord` 状态机 + 唯一入口 `try_reap()`（全局锁、幂等、`ECHILD → lost(reaped_elsewhere)` 不算失败）；容量 4 超限标 `tracking=deferred` 按 FIFO 补位，60 s 无位 → `abandoned(capacity)`；**最终回收保证改准确**——仅插件进程存活期间有保证，提前 `on_unload`/`on_cleanup` 若仍有 `pending` → 记 `leader_reap_on_unload_unresolved`，属已知边界（不再只说「超 60 s 才可能遗留」）；#50 扩为 5 个独立场景（含提前卸载、并发、容量）。

> 修订（v1.18）：F-04 `coding` 降为参考信号、不作激活/自动验证门控；F-05 钩子超时不取消回调，子进程与单飞锁完全由插件自管（deadline 读取配置 `hook_callback_timeout`）。

> 修订（v1.19）：F-05 补两缺口——单飞锁由 M3 closer 入口获取/finally 释放并覆盖整个回调（M2 只断言 lease）、预算 ≤0 → `not_run(budget_insufficient)` 不启动；F-05 验收拆正常预算/异常滞留两场景。

> 修订（v1.20）：F-06 采纳方案 1——全部配置键改**单段名**（`workflow_enabled`、`workflow_level`、`autotest_enabled`、`autotest_commands`、`autotest_timeout_seconds`、`autotest_max_repair_rounds`、`advisor_enabled`）；`autotest_commands` 仍为 dict 值；写明 `choices` 非校验、`secret` 仅 str、`validate shape` ≠ 配置值通过。

> 修订（v1.21）：#13 通过；F-07 宿主更新锁不列入插件卸载残留、验收记录不宣称零残留；F-08 首次 enable 会装默认插件/依赖（运维条件，区分三件事）；U-03 只证明无 gateway 场景，运行中 gateway 行为归 #22 待测。
> 修订（v1.22）：#22 通过——remove/disable 的拒绝由 `profiles_run_elsewhere/<profile>.json` marker 决定而非 gateway 运行本身；无 marker 的 remove 成功但不立即触发 `on_unload`（旧模块驻留，需 reload/重启）；`disable` 触发网关 reload 并 `on_unload`；`--force` 不改 marker。
> 修订（v1.23）：卸载保证统一为 T0 磁盘卸载 → T1 运行时卸载（reload/重启后 `on_unload`）两阶段，零残留判定在 T1；`--force` 遗留 marker 的后续影响仍为源码推断；临时 HERMES_HOME 非 OS 隔离，删除/终止操作逐项限定目标。
> 修订（v1.24）：T1 判定补充——`on_unload` 被调用 ≠ 零残留，须核对线程/子进程与待回收 leader 最终状态；`leader_reap_on_unload_unresolved` 不计入零残留。
> 修订（v1.25）：`abandoned` 状态不计零残留——T1 须另有独立证据证明进程不存在且无 zombie，否则记为未解决回收问题。
> 修订（v1.26）：T1 独立证据须防 PID 复用（pid + starttime/pgid 身份）并覆盖整个进程组，不得仅凭 leader 的 PID 不存在推断无残留。
