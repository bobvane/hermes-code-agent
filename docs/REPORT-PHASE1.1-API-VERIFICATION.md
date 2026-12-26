# 阶段 1.1 报告 —— Hermes v1.1.1 官方 API 只读核实

- 日期：2026-12-25（CST）
- 范围：只读检查 `<HERMES_REPO>`（v1.1.1，commit `4f19896848cf`）源码与内置文档；**未导入/执行任何 Hermes 模块、未启动子进程、未运行任何 `hermes plugins` 命令、未改代码/配置/文档（仅新增本报告）、未触碰生产 Gateway**。
- 结论先行：**纯 Skill 无法实现"按项目自动注入提示"**；原生 `register(ctx)` 与 `hermes_sdk` 都能完成 v2.0 的 2 个行为 + 捆绑 Skill。v1.1.1 文档已把 `register(ctx)` 标为「新插件不建议」，并随包提供 `hermes_sdk`（`API_VERSION = "0.1.0-beta"`）。**建议走 `hermes_sdk + Skill`**；原生 `register(ctx)` 作为同等能力备选（非移除路线）。

## 1. 传统原生 API（`register(ctx)`）现状

| 项 | 事实 | 证据 |
|---|---|---|
| 是否仍可用 | **是**；v1.1.1 仍加载并运行 | `hermes_cli/plugins_loader.py:216-254`（load_package 执行 `__init__.py` 并调用 `register`）；`plugins_context.py` 全文仍是活跃实现 |
| 官方立场 | **新 Python 插件不推荐**：`register(ctx)` 与直接 `ctx.register_*` 标为 deprecated for new Python plugins；既有原生插件继续加载、**无移除日期**（deprecation policy：需 ≥2 个 minor 版本 + 至少 1 个完整自然月通知） | `apps/docs/content/en/developer-guide/plugins/index.md:9-16` |
| 运行时提示 | 用户/项目来源的 legacy 插件会记一条 info：`uses register(ctx). New Python catalog entries use hermes_sdk.Plugin. No removal is scheduled…` | `hermes_cli/plugin_sdk/runtime.py:46-65` |
| 校验 | `hermes plugins validate` 默认接受 legacy；`--require-sdk` 才要求只用 `hermes_sdk` 导入（catalog CI 用） | `hermes_cli/plugin_validate.py:692,752-777`；`sdk-guide.md:67-75` |

## 2. `ctx.register_skill`（原生）

- 定义：`hermes_cli/plugins_content.py:31-76`，挂到 `PluginContext`：`hermes_cli/plugins_context.py:1302`（`from hermes_cli.plugins_content import register_automation_blueprint, register_skill`）。
- 签名：`register_skill(self, name: str, path: Path, description: str = "", frontmatter: Optional[Mapping] = None) -> PluginRegistration`。
- 约束：`name` 不得含 `:`、需匹配 `[a-zA-Z0-9_-]+`；`path` 必须存在（`FileNotFoundError`）；自动命名为 `<plugin_name>:<name>`（portable 插件用 slug）；`frontmatter` 默认从文件解析（`platforms`/`environments`/`requires_apps`/`metadata.hermes` 生效），`description` 缺省取 frontmatter。
- 行为：**只读**、不复制到 `~/.hermes/skills/`；启用期间被 `skills_list` 与系统提示 `<available_skills>` 索引列出；模型用 `skill_view("<plugin>:<name>")` 加载；卸载/禁用随注册账本移除。
- 证据：`plugins_content.py:36-76`；文档 `developer-guide/plugins/index.md:1525-1566`（目录示例 `plugins/<id>/skills/<skill>/SKILL.md`、循环 `ctx.register_skill(child.name, skill_md)`）；`plugins.py:794-811`（`find_plugin_skill`/`list_plugin_skills`/metadata）；`plugins.py:839`（注销时 pop）；`plugins_ledger.py:340`（`_plugin_skills` 在账本内）；`index.md:1603`（插件 skill 不在磁盘 skills 根目录，`find_all_skills()` 不返回）。
- 卸载：注册项由 manager 账本管理，卸载/重载时移除；插件 skill 不落盘，无需清理文件（`plugins_ledger.py:340`、`plugins.py:839`）。

## 3. `register_system_prompt_section`（原生）

- 签名：`register_system_prompt_section(self, id: str, content: str | Callable[[Mapping[str, Any]], str], *, position: str = "after_memory", max_chars: Optional[int] = None) -> PluginRegistration`（`plugins_context.py:1244-1276`）。
- `id` 规则：1–128 小写字符（字母数字 `.` `_` `-`）；`position` 仅允许 `"after_memory"`（`plugins_dispatch.py:129` `SYSTEM_PROMPT_SECTION_POSITIONS = frozenset({"after_memory"})`）。
- **renderer 参数（关键）**：可调用对象收到**只读 session-info 映射**（`MappingProxyType`，`plugins_dispatch.py:840,884`），字段来自 `agent/system_prompt.py:93-106 _plugin_session_info`：
  `session_id, model, provider, platform, profile_name, cwd, conversation_id, client, client_version`（全部 str；不可用为空串）。**`cwd` 来自 `resolve_context_cwd()`**（即 REPORT-06 的会话 override → `TERMINAL_CWD` → 进程 cwd 链），在 prompt 构建时求值。
- **不是** `ctx.session_cwd()`：section 渲染发生在系统提示构建时，拿的是传入的 `info["cwd"]`；`ctx.session_cwd()` 是给 turn hook/tool 用的（见 §4）。**建议 renderer 只用 `info["cwd"]`**。
- 失败语义：renderer 抛异常 → 该 section 跳过并 warning（fail-open，`plugins_dispatch.py:883-897`）；返回非 str 或空白 → 跳过（`:888-893`）；含保留持久化标记 → 跳过（`:894-896`）。
- 大小限制：受 `max_chars` 与全局 section 上限约束（`system_prompt_sections_limit(context_length)`，`plugins_dispatch.py:863-868`），超出 → 替换为「指向保存文件」的 stub（`:172-186`）。
- 缓存/求值时机：**每会话渲染一次并冻结**（`system_prompt.py:125-147 _frozen_plugin_prompt_sections`，快照 `agent._plugin_system_prompt_sections_snapshot`；恢复会话时从已保存 prompt 解析，不重跑插件代码）；重建仅发生在压缩后/refresh/能力变化（`invalidate_system_prompt` `system_prompt.py:933-952`、`conversation_compression.py:2949-2971`、`prompt_refresh.py:91-103`、`conversation_loop.py:831-858`）。因此「按 cwd 激活」按**会话首个 prompt 构建时**判定，会话中改 cwd 不会中途重渲染（除非 prompt 重建）。
- 位置：系统提示 `volatile` 层内、memory 之后（`system_prompt.py:902`），在 AGENTS.md（`context` 层，`system_prompt.py:888-889`）之后。

## 4. `ctx.session_cwd()`（原生）

- 存在：`plugins_context.py:703-706` → `hermes_cli.plugin_session.context_cwd` → `plugin_session.session_cwd()`（`plugin_session.py:204-211`）：`scoped_session_cwd()`（会话声明 cwd）→ 活跃 policy 的 cwd → `scope_terminal_cwd()`（`TERMINAL_CWD`）→ `""`。
- 文档口径：用于 turn hooks、tool handlers、approval hooks（"reads the session from the running turn"）；**在 `plugins.isolation: host` 下模块级形式无会话上下文**；ingress hook（`pre_gateway_dispatch`）里返回 profile 的 terminal cwd；classic CLI 进程内是 launch dir（`plugins.md:1293-1304`）。
- 对 section 的含义：section renderer 无 turn 上下文时不要依赖它；用 `info["cwd"]`（legacy）/`PromptSession.cwd`（SDK，§6）。

## 5. `plugin.yaml` 清单、发现与配置

- 解析：`hermes_cli/plugins_manifest.py:659-702 parse_manifest_file`：
  - `name` 缺省取目录名（`:673`）；`version` 取 YAML 顶层 `version:`（`declared_version`，`:683`）；`description` 缺省 `""`（`:684`）；`requires_hermes` 可选字符串（`:694`）；`config_schema` 经 `_config_schema_entries` 解析（单段键，F-06）；`provides_hooks`/`hooks` 等可选（`:687-693`）。
  - SDK 插件文档示例最小清单仅 `name`/`version`/`description`（`sdk-guide.md:15-21`）。
- 发现/加载：`plugins_loader.py:216-254 load_package` 导入 `<plugin_dir>/__init__.py` 并执行；SDK 判定 `plugin_sdk/runtime.py:25-34 _declaration`：模块导出的 `plugin` 是 `Plugin` 实例且无 legacy `register`（或 `plugin.owns(register)`）时按 SDK 插件激活；否则按 legacy `register(ctx)`。
- 配置读取：
  - 原生 `ctx.get_config(key, default)`（`plugins_context.py:221-242`）：`plugins.entries.<id>.settings` → 该 entry 的 `config` → 旧 `plugins.<id>` section → manifest `legacy_config_key`；只读（`load_config_readonly()`）；点号分段嵌套查找（F-06 已实测单段键一致）。
  - SDK `services.settings.get(key, default)`（`hermes_sdk/services.py:301-322`；`sdk-guide.md:120-123`）：同一查找顺序（settings → config → 旧 section），`set` 只写第一处。
- 校验：`hermes plugins validate`（`plugin_validate.py`）；`hermes plugins manifest --check` 同步/校验 SDK 声明的 `provides_*`（`sdk-guide.md:67-75`；v1.1.1 有 `manifest` 子命令）。

## 6. `hermes_sdk`（v1.1.1 是否存在、能否满足）

- **存在**：`<HERMES_REPO>/hermes_sdk/`（23 个模块）；`hermes_sdk/__init__.py:72 API_VERSION = "0.1.0-beta"`；`Plugin` 类 `hermes_sdk/plugin.py:139`；文档 `apps/docs/content/en/developer-guide/plugins/sdk-guide.md`、`sdk/index.md`。
- **Skill**：`plugin.skill(name, path, description="")`（`plugin.py:385-390`）；path 必须为包内相对文件（`commands.py:353-362 resolve`）；激活时调用 `ctx.register_skill(item.name, path, description=item.description)`（`plugin_sdk/activation.py:352-355`）；文档示例 `plugin.skill("listen", "guide/SKILL.md")` → `reply-note:listen`（`sdk-guide.md:97`）。
- **System prompt section**：`Plugin.system_prompt_section(id, content: PromptContent, *, max_chars=None)`（`plugin.py:529-544`）；`PromptContent = str | Callable[[PromptSession], str] | Callable[[PromptSession, Services], str]`（`surface.py:77`）；`PromptSession` 字段（`surface.py:57-69`）：`session_id, conversation_id, model, provider, platform, profile_name, cwd, client, client_version`；**有 `cwd`**；绑定实现 `plugin_sdk/surface.py:131-150 bind_surfaces` → `ctx.register_prompt_renderer(id, content, max_chars=...)` → 投影为 PromptSession 字段（`plugin_sdk/surface.py:73-88`）→ `ctx.register_system_prompt_section(..., position="after_memory")`（`plugins_context.py:1236-1242`）；renderer 若声明 `services` 参数会收到 Services（`plugin_sdk/surface.py:91-110`），可用 `services.settings.get` 读配置。
- **配置**：`services.settings.get(key, default)`（见 §5）。
- **卸载清理**：`@plugin.setup(ctx)` 可返回 cleanup 或 `ctx.on_cleanup(cb)`（`plugin.py:561-574`、`services.py:1524`）；本插件无资源需清理。
- **校验/工具**：`hermes plugins manifest ./dir`（更新 `provides_tools/provides_hooks/provides_middleware`）、`--check`、`hermes plugins validate ./dir --require-sdk`（`sdk-guide.md:63-75`）；v1.1.1 的 `plugins --help` 已含 `manifest` 子命令。
- **限制/注意**：API 仍标 `0.1.0-beta`；SDK 渲染器固定 `after_memory`（与 legacy 同）；无 SDK 版 `ctx.session_cwd()` 需求（用 `PromptSession.cwd`）；SDK 插件通过模块导出 `plugin = Plugin()` 被识别（不要同时定义 legacy `register`，否则 `_declaration` 返回 None 按 legacy 处理，见 `plugin_sdk/runtime.py:33-34`）。

## 7. 纯 Skill 方案可行性

- 格式：`SKILL.md`（YAML frontmatter `name`/`description`/条件字段 + 正文），目录 `skills/<category>/<skill>/SKILL.md`（`developer-guide/creating-skills.md:25-99`）。
- 安装：`hermes skills install <source|url>` 或放到 `~/.hermes/skills/<name>/SKILL.md`；仓库内 `.hermes/skills`、`.agents/skills` 需 `hermes skills trust` 才加载（`reference/cli-commands.md:1552-1596, 1577`）。
- 呈现：启用后出现在系统提示 `<available_skills>` 索引（名称+描述）与 `skills_list`，并由模型按需 `skill_view` 加载正文；已安装到 `~/.hermes/skills/` 的技能还会自动注册为斜杠命令（`user-guide/cli.mdx:402`）。
- **不能做**：没有「按 `project_roots` 自动判断并在系统提示注入纪律」的机制（无配置、无 renderer、无 project gating）；正文只有模型主动 `skill_view` 时才进入上下文；`hermes skills trust` 对项目内 skill 还多一步人工信任。故纯 Skill 只能覆盖「工作流规则集」，不能覆盖 v2.0 的第 2 个行为（按项目自动提醒）。

## 8. 三种方案比较

| 维度 | A. 纯 Skill | B. 原生 `register(ctx)` + Skill | C. `hermes_sdk` + Skill |
|---|---|---|---|
| 官方定位（v1.1.1） | 官方 skill 机制，非插件 | 可用但**新插件不建议**（deprecated for new plugins，无移除日期） | **官方推荐的新插件路线**（`sdk-guide.md`；`index.md:11-14`） |
| 捆绑 Skill | 直接放 `~/.hermes/skills/` 或项目 `.hermes/skills`（需 trust） | `ctx.register_skill`（只读、命名空间、不落盘） | `plugin.skill(name, "skills/<x>/SKILL.md")`（内部调 `ctx.register_skill`） |
| 按项目自动提醒 | **做不到**（无 renderer/无配置） | `register_system_prompt_section` + `get_config`，renderer 用 `info["cwd"]` | `plugin.system_prompt_section` + `services.settings.get`，renderer 用 `PromptSession.cwd` |
| 配置（2 项单段键） | 无 | `ctx.get_config`（F-06 已实测） | `services.settings.get`（同语义） |
| 代码量 | 0 行 Python | ~80–120 行单文件 | ~70–110 行单文件（声明式） |
| 安装 | copy/`skills install`（项目内还需 trust） | `plugins install --no-deps` → `enable` | 同左（manifest 可用 `plugins manifest --check` 维护） |
| 卸载 | 删文件/`skills` 管理 | `plugins disable` → `remove`（T0/T1、宿主锁已知） | 同左 |
| 未来兼容 | 不受插件 API 变化影响 | 文档已标 deprecated（但无移除时间表；迁移到 SDK 容易） | 当前推荐；API 仍 beta（`0.1.0-beta`） |
| 风险/注意 | 无法满足自动提醒；依赖模型主动加载 | 与官方新插件指南相悖；迁移债务 | beta API 可能变；需导出 `plugin = Plugin()`（不能同时有 legacy register）；需 `plugins manifest --check` |

## 9. 建议

- **选 C（`hermes_sdk` + Skill）**：v1.1.1 已随包提供 SDK，官方文档明确推荐新插件使用；所需 4 个能力（`plugin.skill`、`plugin.system_prompt_section`（PromptSession.cwd）、`services.settings.get`、`plugin.setup/on_cleanup`）在源码中齐全，且与 legacy 走同一底层（`ctx.register_skill` / `register_system_prompt_section`），行为/卸载/校验语义一致（REPORT-03/04/05/06 的结论继续有效）。
- **B 作为退路**：若 SDK beta 在实现期出现阻塞（如 `--require-sdk` 校验或 manifest 漂移问题），可切到 legacy `register(ctx)`，两者所需代码几乎等价、风险可控。
- **纯 Skill 不可选为完整方案**：只能作为「规则集内容」随 C/B 一起交付；若放弃「按项目自动提醒」，才可考虑纯 Skill。
- 仍建议实现前只做 1 次小型验证（获批后）：新 `plugin.yaml` + `plugin = Plugin()` 过 `hermes plugins validate --require-sdk`，以及 `plugin.skill`/`system_prompt_section` 在临时 HERMES_HOME 的实际输出（此前只读核实无法替代运行验证）。

## 10. 未验证 / 边界

- 本报告全部为**源码+文档只读**，未运行 `plugins validate`/`manifest`/安装/卸载，未导入 Hermes 模块；SDK 渲染器/激活的实际运行行为（尤其 `plugin.skill` 路径与 `PromptSession.cwd` 在真实会话的值）待实现阶段小验证。
- `ctx.register_skill`/SDK 的卸载时注销路径依据 `plugins_ledger.py:340`、`plugins.py:839` 推断，未运行卸载验证（REPORT-05 的 T0/T1 结论来自 legacy 插件实测，SDK 插件同样走 `plugins remove`，但 SDK 路径未单独实测）。
- 纯 Skill 是否可通过其他配置（如手动 `--skills`/system prompt 里只列索引）实现部分提醒，未进一步研究；结论按现有文档「正文按需 `skill_view`」。
