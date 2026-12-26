# M0 阶段报告 06 —— #16 Hermes 原生 AGENTS.md 注入行为核实

- 日期：2026-12-25（CST）
- 授权：仅 M0 #16（按本轮指令；不改 PLAN/DESIGN/README、不写代码、不做其他 M0、不做 E-1/E-1b）。
- 指令给定基准：v1.25 / `106a955`（当前仓库 HEAD 为 `c72befe`=v1.26，仅文档差异，不影响源码核实）。
- 源码：Hermes v1.1.1（`4f19896848cf`），只读审计；未改动。
- **证据等级分开**：① 源码证据（静态阅读）；② 隔离实测（调用真实 Hermes 函数，无模型）；③ **真实模型回合端到端：未做**（见 R-28）。

## R-26 源码证据（file:line / 函数 / 调用链）

### 1) 注入入口与调用链
- 组装：`agent/system_prompt.py:850` `build_system_prompt_parts(agent, system_message)` → `_context_files_part(agent, ctx_len, soul_loaded)`（`agent/system_prompt.py:829-846`）→ `agent/prompt_builder.py:1967` `build_context_files_prompt(cwd=..., skip_soul=soul_loaded, context_length=ctx_len, allow_install_tree_fallback=agent.platform in ("cli","tui"), home_override=...)`。
- 输出以 `# Project Context\n\nThe following project context files have been loaded and should be followed:` 为头，每文件一节 `## <label>`（`prompt_builder.py:2003-2005`；`_context_section` 经 `_scan_context_content` 扫描并截断）。
- 其余入口：`hermes_cli/prompt_size.py:158`、`agent/context_breakdown.py:212-214`、`/context` manifest 走 `agent/context_file_sources.py:67,76`（同一 `discover_context_files` 枚举，`prompt_builder.py:1885`）。

### 2) 目录搜索链（AGENTS.md）
- `_agents_md_directory_chain(cwd_path)`（`prompt_builder.py:1820-1828`）：`current = cwd.resolve()`；`root = _find_git_root(current)`；**无 git 根**（或 root==cwd、或 cwd 不在 root 下）→ 只搜 `[cwd]`（**不向上搜索非 git 父目录**）；有 git 根 → `[root, root/<第一层>, ..., cwd]`，**顺序 git 根 → cwd**（越深越靠后）。
- `_agents_md_candidates(cwd_path)`（`:1830-1846`）：对链上每个目录依次检查 `AGENTS.override.md` → `AGENTS.md` → `agents.md`；**每目录内首个"存在且内容非空"者胜出**（空/不可读会落到下一个名字）；label：cwd 目录用文件名本身，祖先目录用相对路径（实测 `../../AGENTS.override.md` 等）。
- `_load_agents_md(cwd_path)`（`:1923-1944`）：链上所有非空命中**合并**（`\n\n` 连接、各带 `## label` 出处）；相同内容去重（`seen_content`）；多节时整链再受 `_truncate_content(..., "AGENTS.md (directory chain)")` 上限；单命中输出与历史单文件行为一致。

### 3) 类型优先级与 CLAUDE.md / .cursorrules
- `build_context_files_prompt` 内（`:1988-1993`）**只加载一种项目上下文类型**（`or` 链，首个非空胜出）：
  `.hermes.md/HERMES.md`（`_load_hermes_md`，`:1915-1921`；`_find_hermes_md` 向上到 git 根找最近）→ **AGENTS.md 目录链** → `CLAUDE.md/claude.md` → `.cursorrules` + `.cursor/rules/*.mdc`。
- `_claude_md_candidates`（`:1849-1861`）与 `_cursorrules_candidates`（`:1864-1874`）：**只看 cwd，不沿目录链**；CLAUDE.md 是 `CLAUDE.md`→`claude.md` 首个非空；`.cursorrules` 与 `.cursor/rules/*.mdc` 全部**拼接**（`_load_cursorrules` `:1955-1964`）。
- 例如某目录有 AGENTS.md（非空）→ 同目录 CLAUDE.md、.cursorrules 都**不加载**（被更高优先级类型遮蔽）；但 `discover_context_files` 会把它们都枚举出来（清单与加载不同）。

### 4) 搜索起点（cwd）从哪来
- `_context_files_part`（`system_prompt.py:829-846`）：`cwd = resolve_context_cwd(include_session_override=not launch_artifact)`；`agent.runtime_cwd.resolve_context_cwd`（`agent/runtime_cwd.py:117-131`）：**会话 override（`set_session_cwd`）→ `TERMINAL_CWD`（`scope_terminal_cwd()`）→ None**。
- `cwd=None` 时 `build_context_files_prompt` 用 `_context_cwd_path(None)` = `Path(os.getcwd()).resolve()`（`prompt_builder.py:1892-1904`；cwd 不可解析则跳过项目上下文）。
- 守卫：`_project_context_suppressed`（`:1905-1913`）——当 `cwd` 参数为 None（回退到启动目录）且平台非 cli/tui 且目录在 Hermes 安装树内 → 跳过（不加载 Hermes 自己的贡献者 AGENTS.md）；`safe_worker_enabled()` 或 `host_feature_enabled("context_files")` 为假直接返回空（`:1980-1981`）。

### 5) 读取时机、缓存与相对顺序
- 构建：`build_system_prompt(agent, system_message)`（`system_prompt.py:916-930`）→ 把 `stable/context/volatile` 三层拼为完整 prompt，结果缓存在 `agent._cached_system_prompt`；docstring 明言 "only rebuilt after compression"。
- 每回合：`agent/turn_context.py:1654-1657`——`_cached_system_prompt is None` 时才 `restore_or_build_system_prompt`（`conversation_loop.py:805-870`：会话 DB 里已有存好的 system prompt 就**原样恢复**，否则新构建）。
- 失效重建：`invalidate_system_prompt`（`system_prompt.py:933-952`）在压缩后（`conversation_compression.py:2949-2971`）、`prompt_refresh.py:91-103`、bot 能力 epoch（`conversation_loop.py:831-858`）、会话切换等调用。**结论：AGENTS.md 不在每轮重读；会话内修改文件要等到下一次 prompt 重建（新会话/压缩/refresh）才生效**（触发点只做了源码核对，未逐项实测）。
- 层内顺序（`build_system_prompt_parts` `system_prompt.py:850-913`）：
  `stable`（身份/指导/coding 前言）→ `context`（调用方 `system_message` → **项目上下文文件**（`:888-889`）→ workspace 快照）→ `volatile`（skills 索引 → memory → **插件 `system_prompt_section` 块**（`:902`，`position` 只允许 `after_memory`，`plugins_dispatch.py:129`；每会话冻结一次 `system_prompt.py:125-147`）→ profile 行 → 时间戳 → 运行环境提示）。
  即：**AGENTS.md 在插件 `system_prompt_section` 之前**；插件段只能加在 memory 之后。
- 插件 `pre_llm_call` 的 context：注入**用户消息**而非 system prompt（`turn_context.py:1097-1101`、`:125-151`）——与 AGENTS.md（system prompt 的 context 层）不在同一位置，每轮可出现。

### 6) `--in DIR`
- `hermes_cli/main.py:1240-1252` `_resolve_chat_session_args` 首行 `_apply_in_dir(args)`（别名 `hermes_cli.main_resume_args.apply_in_dir`，`:8-35`）：校验目录存在 → **`os.chdir(target)`** → `args.no_restore_cwd = True` → **若 `TERMINAL_CWD` 环境变量原本非空，则更新为 target；未设则保持未设**（后续上下文发现回退到新进程 cwd）。因此 `--in` 会改变上下文搜索起点（cwd 和/或 TERMINAL_CWD）。

### 7) 子代理（delegate_task）与规则文件
- `agent/subagents/spawn.py:339`：**子代理以 `skip_context_files=True` 构建**（不继承父的 system prompt/缓存，父的 AGENTS.md 文本不会自动出现在子里）。
- 但 `agent/subagents/progress.py:177-212` `_build_child_system_prompt(workspace_path=...)`：若 `workspace_path` 非空，会在子系统的 prompt 里追加 `_CONTEXT_FILES_INTRO + build_context_files_prompt(cwd=str(workspace_path), skip_soul=True)`——**子代理用同一个发现函数、以自己的 workspace_path 为 cwd 重新搜索**；`skip_soul=True` 不带 SOUL.md。
- `workspace_path` 来自 `_resolve_workspace_hint(parent_agent)`（`progress.py:233-268`）：依次取 `scope_terminal_cwd()`、父的会话 cwd / `_subdirectory_hints.working_dir`（SSH 用 `session_cwd`）、`parent.terminal_cwd`、`parent.cwd`，首个存在的绝对目录；**全无 → None → 子代理 prompt 不含任何项目上下文文件**。
- `spawn.py:281-283` 只传 `workspace_path=_resolve_workspace_hint(parent_agent)`（没有任务级 workspace 参数）。

## R-27 隔离实测（真实 Hermes 函数，无模型调用）

环境：临时目录 `<HERMES_HOME>/cache/scratch/m0-s6-nhhxdicy`（已删），临时 `HERMES_HOME=<TEST_HOME>`；python 用已提交的 venv（`-I`）；脚本直接调用真实 `build_context_files_prompt`、`discover_context_files`、`_build_child_system_prompt`、`resolve_context_cwd`、`apply_in_dir`。测试树（`<T>/proj` 为 git 仓库）：
`proj/{AGENTS.override.md=ROOT_OVERRIDE, AGENTS.md=ROOT_AGENTS, agents.md=ROOT_LOWER, CLAUDE.md=ROOT_CLAUDE, .cursorrules=ROOT_CURSOR}`、`proj/sub/{AGENTS.md=SUB_AGENTS, CLAUDE.md=SUB_CLAUDE}`、`proj/sub/deep/{AGENTS.override.md=DEEP_OVERRIDE, AGENTS.md=DEEP_AGENTS, CLAUDE.md=DEEP_CLAUDE, .cursorrules=DEEP_CURSOR}`；另有 `outside/{AGENTS.md=.CLAUDE.md}`（非 git）、`nongit/parent/{AGENTS.md}`+`parent/child/{AGENTS.md}`、`hermeproj/{.hermes.md,AGENTS.md}`、`claudeproj/{CLAUDE.md}`、`cursorproj/{.cursorrules,.cursor/rules/a.mdc}`、`emptyov/{空 AGENTS.override.md, AGENTS.md}`。

| 用例（cwd） | 实际加载（marker） | 结论 |
|---|---|---|
| `proj`（根） | `ROOT_OVERRIDE`（`## AGENTS.override.md`）；其余全 false | override 胜 AGENTS.md/agents.md/CLAUDE/.cursorrules |
| `proj/sub` | `ROOT_OVERRIDE` + `SUB_AGENTS`（标签 `## ../AGENTS.override.md`、`## AGENTS.md`）；`SUB_CLAUDE` 不加载 | 链合并（根→子），仅 AGENTS 类型 |
| `proj/sub/deep` | `ROOT_OVERRIDE` + `SUB_AGENTS` + `DEEP_OVERRIDE`（`## ../../AGENTS.override.md`、`## ../AGENTS.md`、`## AGENTS.override.md`）；`DEEP_AGENTS/DEEP_CLAUDE/DEEP_CURSOR` 不加载 | 多层合并；每目录 override 优先 |
| `outside`（项目外，有 AGENTS+CLAUDE） | 仅 `OUTSIDE_AGENTS` | **项目根 AGENTS 不会被加载**；cwd 自身的 AGENTS 生效 |
| `nongit/parent/child` | 仅 `CHILD_NONGIT_AGENTS` | 无 git 根时**不向上**查找父目录 AGENTS |
| `hermeproj`（.hermes.md + AGENTS.md） | 仅 `HERMEPROJ_HERMESMD` | `.hermes.md` 优先，AGENTS 链被遮蔽 |
| `claudeproj`（仅 CLAUDE.md，git） | `CLAUDEPROJ_CLAUDE` | AGENTS 缺位时加载 CLAUDE.md（仅 cwd，不链） |
| `cursorproj` | `CURSORPROJ_RULES` + `CURSORPROJ_MDC`（两节） | `.cursorrules` 与 `.cursor/rules/*.mdc` 拼接 |
| `emptyov`（空 override + AGENTS.md） | `EMPTYOV_AGENTS` | 空 override 落空后由 AGENTS.md 胜出 |
| `discover_context_files(proj/sub/deep)` | 列出 agents_md 3 节 + claude_md（DEEP_CLAUDE）+ cursorrules（DEEP_CURSOR） | 清单会枚举全部候选类型；实际加载仍只按优先级取一类 |
| 子代理 `_build_child_system_prompt(workspace_path=proj/sub)` | 含 `ROOT_OVERRIDE`+`SUB_AGENTS`，不含 deep | 子代理**自行按 workspace 重搜**并拼接 |
| 同上 workspace=proj/sub/deep | 含 root+sub+deep | 同上 |
| 同上 workspace=None | 无任何 marker | 无 workspace 时子代理不带项目规则 |
| `resolve_context_cwd` | TERMINAL_CWD 未设→`None`（随后 `cwd=None` 实测取进程 cwd=`proj/sub/deep` 并加载 root+sub+deep）；`TERMINAL_CWD=proj/sub`→该路径；`set_session_cwd(outside)`→outside | 优先级 会话 override > TERMINAL_CWD > 进程 cwd（ERN）已实测 |
| `apply_in_dir` | TERMINAL_CWD 预置 `proj` → 调用后 chdir 到 `outside` 且 TERMINAL_CWD 更新为 `outside`；TERMINAL_CWD 未设 → 调用后 chdir 且 TERMINAL_CWD 仍为 None；`no_restore_cwd=True` | `--in` 改变搜索起点；未设 TERMINAL_CWD 时靠 chdir 生效 |

（注：本会话 shell 环境里 `TERMINAL_CWD=<ROOT_HOME>` 已被外部设置，测试中显式 `env -u TERMINAL_CWD` 以隔离；真实 gateway 每会话 TERMINAL_CWD 由宿主按 profile/session 注入，未在真实 gateway 上验证。）

## R-28 未验证 / 不能宣称的部分（证据等级 ③）

- **真实模型回合端到端**：未执行（临时 HERMES_HOME 无模型凭据，未调用模型）。因此"模型实际收到的最终 prompt 字节/缓存命中/真实 gateway 上的注入时序"未端到端实测；上述均来自真实函数的直接调用 + 源码。
- `/context` 命令与 Desktop/TUI 面板的实际显示未测。
- prompt 重建的每个触发点（压缩、refresh-prompts、会话切换、压缩后恢复）未逐项运行时验证（仅源码阅读）。
- 真实 gateway（多 profile、`_SESSION_CWD`）与桌面（`_context_cwd_is_launch_artifact`）差异未实测。
- 子代理：未通过真实 `delegate_task` 回合验证（只调用 `_build_child_system_prompt` 真实函数）；子代理是否继承父的插件 system_prompt_section / pre_llm_call 未测。

## 源码 vs 实测差异

- 未发现差异；上表实测结果与 `prompt_builder.py:1820-2006` 源码一致。

## 对插件设计的影响（仅结论提示，未改文档）

1. **原生注入不保证覆盖项目根**：当会话 cwd 在项目外（或在非 git 目录的子目录）时，`<primary_path>/AGENTS.md` 不会被加载；仅有项目根 AGENTS 时不能依赖它进入模型 prompt。
2. **类型遮蔽**：项目若同时有 `.hermes.md` 或仅 CLAUDE.md（无 AGENTS），AGENTS.md 不会被选；`.override` 文件会整份替换项目 `AGENTS.md`。
3. **缓存**：会话内新增/修改 AGENTS.md 不会在下一轮自动生效（需 prompt 重建）；插件如果要在收尾兜底/系统提示补充 AGENTS 内容，应从 `primary_path` 读取并在文案里标注来源，且避免与原生注入重复。
4. **子代理**：子代理按 `workspace_path`（`TERMINAL_CWD`/父 cwd）重新发现而不是继承父的渲染文本；若父会话 cwd 与项目根不同，子代理看到的与父可能不同（或为空）。
5. **`--in`**：会改变 cwd/TERMINAL_CWD；与"项目绑定"激活口径不同源，插件设计不能把 `--in` 目录等同于 `primary_path`。

## 未解决 / 待后续

- AGENTS.md 截断上限的具体数值（`_truncate_content` 预算随 `context_length` 变化）未展开实测；多节合并上限未测。
- `/context` manifest 的实际输出、`discover_context_files` 对 containment 拒绝的展示未测。
- 子代理的 `workspace_path` 在真实 gateway/多会话下的解析结果未实测。
- cwd 在 `$HOME` 下时 `_project_root` 的 containment narrowing（`_containment_root`）行为未实测（源码存在）。

## 隔离与清理

- 临时目录清单：`<HERMES_HOME>/cache/scratch/m0-s6-nhhxdicy`（含 `proj/`、`outside/`、`nongit/`、`hermeproj/`、`claudeproj/`、`cursorproj/`、`emptyov/`、`home/`、`harness.py`、`s2.sh`）与标记文件 `…/scratch/.m0_s6_T`——**均已删除**（`rm -rf` 仅指向该确切临时目录；复查 `temp absent`）。
- 真实环境复核：`<HERMES_HOME>/config.yaml` sha256 `<HASH>`、`.env` sha256 `<HASH>`、`projects.db` mtime <TS>、`<HERMES_HOME>` 下 gateway 状态文件 <TS>、socket 文件 <TS>、`plugins/`（`.install-metadata.json`、`.install-metadata.json.lock`、`google`、`hermes-mobile-app-connector`、`qqbot`、`weixin`）均与基线一致；gateway <PID> 存活；Hermes 源码 `git status` 干净；未读取 `projects.db`/`state.db` 内容；未写插件实现代码；未修改 PLAN/DESIGN/README。
