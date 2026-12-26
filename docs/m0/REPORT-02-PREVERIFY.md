# M0 阶段报告 02 —— #1/#2 `pre_verify` 同步阻塞与 payload 核实

- 日期：2026-12-25（CST）
- 依据：M0 阶段 01 评审通过（F-01 批准用 venv runner，仅限隔离实验）；本轮授权仅覆盖 **#1/#2**。
- 隔离条件：临时 `HERMES_HOME=<T>/home`（`<T>` 在 scratch，已删除）；临时测试项目 `/var/tmp/m0proj-NwxT`（已删除）；探针插件 `m0-probe`（`plugin.yaml` + 15 行 `register(ctx)` 注册 `pre_verify` 钩子，记录 payload 到日志、按环境变量返回 `continue`/`None`/抛错/睡眠），**非实现代码**。所有命令用已批准 venv runner（`hermes_cli.main` via `runpy`，`-I`）。
- 真实环境：未改；复核见 R-13。

## R-08 触发时机与门控（源码 + 真实 gate 函数）

源码位置（Hermes v1.1.1 `4f19896848cf`）：
- 调用点：`agent/turn_final_response.py:417` `apply_stop_gates(...)`。
- `apply_stop_gates` 内顺序：late-LSP → finite-turn background completions → verify-on-stop → **pre_verify** → kanban（`agent/turn_stop_gates.py:135-218`；pre_verify 在 `:208-218`，`_pre_verify_nudge` 定义 `:54-77`）。
- 门控条件（`_pre_verify_nudge`）：
  1. `agent._turn_file_mutation_paths` 非空（本轮有文件改动）；否则直接 `None`。
  2. `has_hook("pre_verify")` 为真（有插件注册）；否则直接 `None`。
  3. `attempt < max_verify_nudges()`（默认 3，`agent/verify_hooks.py`）；否则 `None`。
  4. `coding = agent._resolved_is_coding`（会话内缓存一次）；为 `None` 时用 `is_coding_context(platform=agent.platform or "")` 解析并写回缓存。
- 触发效果（`apply_stop_gates`）：
  - 钩子返回非空消息 → `agent._pre_verify_nudges += 1`；`final_msg["finish_reason"] = "verify_hook_continue"`；向 messages 追加合成 user 消息（`_pre_verify_synthetic: true`）；返回 `StopGateVerdict(continue_turn=True, final_response=None, pending_verification_response=<原回复>, …)`。
- 返回契约（`hermes_cli/plugins.py:1501-1521`）：接受 `{"action":"continue"|"block","message":...}`（或 `decision`/`reason`），**第一个非空消息生效**，其余返回（含 `None`/非 dict/空消息）视为放行。

实测（真实 `apply_stop_gates` + 真实 `_pre_verify_nudge`，fake agent 仅提供所需属性）：
- `gate` 场景（mode=continue）：`{"continue_turn": true, "final_response": null, "finish_reason": "verify_hook_continue", "agent_pre_verify_nudges": 1, "n_messages": 4, "last_msg": {"role":"user","content":"M0 continue: run tests","_pre_verify_synthetic":true}}`。
- `nofile` 场景（`_turn_file_mutation_paths=set()`，mode=continue）：`ret=null`，钩子调用次数不变 → 无改动不触发。
- 无插件注册 / `attempt>=3` 时 `_pre_verify_nudge` 直接 `None`，不调用钩子（源码条件，实测见 R-12）。

结论：**通过**（触发点、顺序、门控、返回处理均已核实）。

## R-09 同步阻塞 / 超时 / 异常（失败路径差异）

`plugins.hook_callback_timeout` 默认 30 s（`hermes_cli/config_defaults.py:1649`）；`pre_verify` 在 `_HOOK_TIMEOUT_BOUNDED_HOOKS` 内（`hermes_cli/plugins_dispatch.py:47`），有界 fail-open。

| 场景 | 设置 | 实测结果 |
|---|---|---|
| 正常 return continue | hook 立即返回 | `ret="M0 continue: run tests"`，elapsed 0.001 s |
| return None | hook 立即返回 None | `ret=null`，elapsed 0.001 s |
| 抛异常 | hook `raise RuntimeError` | `ret=null`，elapsed 0.001 s；stderr 警告 `Hook 'pre_verify' callback _hook (plugin 'm0-probe') raised: M0 deliberate hook error …`（**不冒泡、fail-open**） |
| 同步阻塞 | hook `sleep(2)`（默认 30 s 超时） | `ret="M0 after sleep"`，**elapsed 2.001 s**（调用方线程被同步阻塞） |
| 超时 | `config set plugins.hook_callback_timeout 1` + hook `sleep(3)` | `ret=null`，**elapsed 1.001 s**；警告 `Hook 'pre_verify' callback _hook (plugin 'm0-probe') timed out after 1s — skipping`（fail-open，worker 被放弃） |

说明：超时路径返回 `None` 与「钩子返回 None」在调用方不可区分（都是放行）；插件侧必须自行保证钩子短于超时并在内部兜底。

结论：**通过**。

## R-10 Payload 结构（实际观察到）

`events.jsonl` 实测一条（mode=continue、`_resolved_is_coding=True`）：
```json
{"session_id":"sess-m0","platform":"cli","model":"m0-model","coding":true,"attempt":0,
 "final_response":"final answer","changed_paths":["/tmp/m0/proj/a.py"],
 "telemetry_schema_version":"hermes.observer.v1"}
```
- 字段：`session_id`、`platform`、`model`、`coding`（bool）、`attempt`（int，初值 0，每次 continue 后 +1）、`final_response`（str）、`changed_paths`（list[str]，来自 `_turn_file_mutation_paths` 排序）、**`telemetry_schema_version`（新发现，值 `hermes.observer.v1`；DOCS 未列）**。
- 类型：`session_id/platform/model/final_response` 为 str，`coding` bool，`attempt` int，`changed_paths` list；无 `task_id`/`turn_id`/`conversation_id`（与 hooks 文档一致）。
- 钩子调用签名按关键字参数传入（探针用 `**kw` 收到）。

结论：**通过**（注意新增 `telemetry_schema_version` 字段；设计文档可补记，但不要依赖）。

## R-11 `coding` 标志的真实解析规则（重要发现）

源码：`agent/coding_context.py:262-277`（`_detect_profile`）：`mode=auto`（默认，`agent.coding_context` 配置）下，`coding=True` 仅当：
1. `platform` ∈ `{"cli","tui","acp","desktop",""}`（`:30`；否则 GENERAL），**且**
2. `cwd` 是代码工作区：有项目标记（`pyproject.toml`/`package.json`/`AGENTS.md`/`CLAUDE.md`/`Makefile` 等，`:32-38`；`_marker_root` 会跳过 `$HOME` 与 `gettempdir()`，`:220-232`），或 git 根（≠ `$HOME`）内存在代码扩展名文件（`.py/.js/...`，`:236-276`）。
3. `cwd` 解析：`resolve_agent_cwd()` = 配置的 cwd（`TERMINAL_CWD`/`terminal.cwd`）否则进程 `os.getcwd()`（`agent/runtime_cwd.py:117-119`）；`_pre_verify_nudge` 调用 `is_coding_context(platform=...)` 不传 cwd。
4. `agent.coding_context` 可设 `on`（强制 coding）/`off`（强制 general）/`auto`/`focus`（`:192-196, 266-269`）。

实测：
- cwd 在 `TMPDIR`（`/vol1/hermes/cache/scratch/m0proj`，即使 `git init`）：`coding=false`（marker 跳过 temp root）。
- cwd 在 `/var/tmp/m0proj-NwxT`（有 `pyproject.toml`）+ `TERMINAL_CWD` 指向它：`is_coding_context_cli=true`，payload `coding=true`。
- 只 `cd` 到项目但不设 `TERMINAL_CWD`：`resolve_runtime_mode` 的 cwd 为 `/root`（默认启动目录）→ `coding=false`。

**设计影响（提请评审）**：本插件若以 `coding=true` 作为门控，在以下真实场景会被静默跳过：
- Hermes 会话的工作目录不是「代码工作区」（无项目标记、无代码文件的纯文档/资料仓库——**当前 hermes-code-agent 仓库在加代码前正是如此**：只有 `README.md`/`docs/`/`.git`）；
- `TERMINAL_CWD`/`terminal.cwd` 指向 `TMPDIR` 或 `$HOME`；
- gateway/非交互 platform 不在白名单。
建议在 M1 设计中把「本插件激活」与 Hermes 的 `coding` 标志解耦（或仅作为参考信号，不做硬门控），并在体检里提示 `agent.coding_context` 可设 `on` 强制开启。此项需评审裁决。

## R-12 `attempt` 与 `max_verify_nudges` 实测

- 直接调用 `_pre_verify_nudge(agent, "…", attempt)`（mode=continue，默认 `max_verify_nudges=3`）：
  `attempt=0 → 调用 1 次，返回消息`；`1 → 调用 1 次，返回消息`；`2 → 调用 1 次，返回消息`；`3 → 调用 0 次，None`；`4 → 调用 0 次，None`。
- continuous `apply_stop_gates`（同一 agent 连续 4 次）：`continue_turn` 依次 `true,true,true,false`；`agent._pre_verify_nudges` 依次 `1,2,3,3`；第 4 次 `finish_reason=null`（放行）。
- 与 PLAN「attempt 从 0 起、最多 N 次 continue」一致；确认 `max_verify_nudges` 是宿主侧硬上限，模型可见的 continue 次数 = min(插件允许, 3)。

结论：**通过**。

## R-13 环境、耗时与清理

- 在临时 HERMES_HOME 下用 runner `plugins enable m0-probe`：成功，但耗时 **约 107 s**，期间输出 `Waiting for the default plugin install to finish…`；后续 `plugins list` 显示 `m0-probe enabled user`。（观测，供后续实验估计耗时。）
- 临时 `config set plugins.hook_callback_timeout 1` 成功（写入 `<T>/home/config.yaml`）。
- 清理：删除 `<T>` 与 `/var/tmp/m0proj-NwxT` 后核对真实环境：
  - `config.yaml` sha256 `6dc080e4…`、`.env` sha256 `a21f5227…`、`projects.db` mtime 1798170315、`gateway.pid`/`gateway.sock` mtime、`plugins/`、`plugin-data/` 均与阶段 01 基线一致；gateway 17835 存活。
  - 未读取 `projects.db`/`state.db` 内容（未用 E-1/E-1b）；未写实现代码；未改核心。

结论：**通过**。

## 未验证 / 待下阶段

- **U-01 端到端真实回合**：本阶段未启动真实模型回合（`hermes chat -q …` 需要模型凭据/本地 mock provider；临时 HERMES_HOME 无凭据）。已直接调用真实 `apply_stop_gates` / `_pre_verify_nudge`（即 `turn_final_response.py:417` 所调函数）并用忠实 fake agent 验证，**真实对话循环中的触发时机标为「未验证」**；如需，可在后续阶段用本地 OpenAI 兼容 mock server 补测（需另批）。
- **U-02 `coding` 门控的设计影响**见 R-11，需评审决定是否调整 PLAN §6 的 `coding=false → skipped` 规则。
- 本轮授权项 #1/#2 已完成；#12、#13 及 M1/实现代码未触碰。
