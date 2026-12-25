# hermes-code-agent 设计草稿（M0 后定稿）

> 状态：调研阶段草稿。只写实现层细节；产品定位、约束、里程碑、验收口径见 `docs/PLAN.md` v1.1。M0 核实后本文才定稿。

## 1. 模块

| 模块 | 职责 |
|---|---|
| `plugin.yaml` | manifest v2 清单 |
| `__init__.py` | `register(ctx)`：注册 hook、技能、命令；持有进程内状态 |
| `activation.py` | 生效判定（会话→项目→主目录）+ 缓存与主动失效 |
| `workflow.py` | 系统提示段 + `pre_llm_call` 每轮提醒与任务状态提示 |
| `verifier.py` | 同步验证：命令解析/校验、argv 执行、超时杀进程组、快照指纹、状态机、回灌消息 |
| `advisor.py` | 配置体检（只读） |
| `cli.py` | `hermes code-agent status` 与 `/code-agent status` |
| `skill/SKILL.md` | 规则集（单一来源） |

v0.1 **不注册** `post_tool_call`、`pre_tool_call`、`transform_tool_result`。

## 2. activation.py

- `resolve(session_id)` → `ActivationResult(active, project_id, primary_path, reason)`。
- 读取：
  1. `persistence_assembly.open_persistence_reader(profile_scope().profile_dir)` → `store.sessions.get(sid).as_session_row()["project_id"]`；
  2. `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` 查 `SELECT primary_path FROM projects WHERE id=? AND archived=0`；
  3. `Path(p).resolve()` 后必须是目录。
- 缓存：`session_id → (expires_at, result)`，TTL 10 s + LRU 256；`pre_llm_call` 每次复核并失效（`project_id` 变了、项目归档、目录消失 → 立即失效）。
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
  if attempt >= max_repair_rounds: return None
  cmd = autotest.commands.get(project_id)        # argv 列表；未配置 → None
  if not cmd: return None
  if terminal backend != local: return None
  snap1 = fingerprint(project_id, changed_paths)
  if snap1 is None: return None                   # 读不到 → not_run
  res = run_argv(cmd, cwd=primary_path, timeout=min(timeout_seconds, budget()), env=minimal_env())
  snap2 = fingerprint(project_id, changed_paths)
  if snap2 != snap1: record stale; return None    # 期间被外部改过，不作证据
  if res.returncode == 0: record pass; return None
  if timeout: return {"action":"continue","message":"自动测试超时（>Ns），请用 terminal 跑完整测试并修复后结束。"}
  return {"action":"continue","message":"自动测试未通过（<cmd>）：<摘要> 修复后重跑测试再结束。"}
```

要点：

- **命令**：`autotest.commands` 是 `project_id → argv 列表`（如 `["pytest","-q"]`）；`subprocess.Popen(cmd, shell=False, ...)`，不经 shell；拒绝空列表/non-str 项。
- **预算**：`timeout_seconds` 默认 20，硬上限 `hook_budget − 5`（`plugins.hook_callback_timeout` 默认 30 → 上限 25）；M0 实测钩子阻塞安全性。
- **环境**：白名单 `PATH`、`HOME`、`LANG`、`LC_ALL`、`TMPDIR`、`VIRTUAL_ENV`、`PYTHONPATH`；剔除 `*_API_KEY`、`*_TOKEN`、`*_SECRET`。
- **进程**：`start_new_session=True`（POSIX）/ `creationflags=CREATE_NEW_PROCESS_GROUP`（Windows）；超时 `killpg(SIGKILL)`；`ctx.on_unload` 记录并终止仍在跑的子进程（同步调用期间被卸载的边界情况）。
- **指纹**：`changed_paths`（`pre_verify` 传入）+ 项目根清单文件（`pyproject.toml`、`package.json`、`pytest.ini`、`tox.ini`、`setup.cfg`、`go.mod`、`Cargo.toml`）；每项 `(path, mtime_ns, size)`，≤256 KB 文件加 `sha256`；stat 失败 → 返回 `None`（`not_run`）。
- **状态**：执行状态 `queued/running/completed`（同步执行下只在内部瞬时存在）；验证结果 `pass/fail/timeout/stale/not_run`；`not_run` 时诊断可见、不当作通过。
- **输出**：`redact_sensitive_text`（若白名单可用）或常见模式（`token/secret/password/key=`、`Bearer …`、URL 凭据）+ 头 10 行/尾 30 行 + ≤4000 字符 + 字节上限。
- **无基线**：首次也如实报告失败，摘要附「若为改动前已存在，请说明」。
- **manual 测试不记账**：只信插件自己子进程的退出码。

## 5. advisor.py / cli.py

- 体检项：`checkpoints.enabled`、审批/工具授权、自动压缩开关、`agent.max_verify_nudges`、auto-lint；逐项「当前值 → 建议值 → 可复制命令」，不代改。
- 观测：`last_activation_ms`、`last_pre_llm_ms`、`last_pre_verify_ms`、`last_verify_result`、`last_error_code`（进程内存）。
- `hermes code-agent status`：插件版本、`requires_hermes`、各开关、`autotest.commands` 的键、当前全局体检值。
- `/code-agent status`（`ctx.register_command`）：会话激活状态/原因、项目/主目录、探测到的建议测试命令、最近验证结果与摘要预览。

## 6. skill/SKILL.md 纲要

- 流程：理解 → `/plan` → 小步修改 → 验证 → 修复 → 审查 → 文档 → 交付。
- 文档契约：架构/设计/roadmap 关键节点更新，diff 请用户批准；文档放 `docs/`。
- 任务状态：`.hermes/code-agent/current-task.md`（目标/已完成/剩余）、`decisions.md`（已定约束）、`verification.md`（测试与结果）。
- 多代理：Explorer 只读；Implementer 写；Reviewer 审；Tester 验证；同一文件串行、不同文件可并行；Git 操作由主代理统一执行；子代理编辑须主代理复验。
- 禁止：破坏性 git（`reset --hard`、强推）、未授权改全局配置、泄露密钥。

## 7. 配置（v0.1）

`workflow.enabled`、`workflow.level`、`autotest.enabled`、`autotest.commands`（dict）、`autotest.timeout_seconds`（20）、`autotest.max_repair_rounds`（2）、`advisor.enabled`。`config_schema` 用扁平映射与上述类型。

## 8. M0 契约核实清单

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
