# 阶段二报告 —— 最小 hermes_sdk 插件实现

- 日期：2026-12-25（CST）
- 授权：总指挥阶段二指令（方案 C：`hermes_sdk` + Skill）。仅改动 `<REPO>` 内文件；**未执行任何 `hermes plugins …` 命令、未安装/启用/禁用/卸载插件、未改 Hermes 源码/配置、未触碰生产 Gateway/宿主/Docker、未推送 GitHub**。
- 开始前核对：分支 `main`、HEAD `f5658b5`（含阶段 1.1 提交）、工作区干净、`docs/PLAN.md` 为 v2.0 轻量基线、`docs/REPORT-PHASE1.1-API-VERIFICATION.md` 存在——与报告一致。
- 说明：本文引用的 `tests/` 路径属于历史测试记录；当前公开发布包不包含 `tests/` 目录。

## 1. 实际实现的文件与功能

| 文件 | 行数 | 内容 |
|---|---|---|
| `plugin.yaml` | 13 | 清单：`name: hermes-code-agent`、`version: 0.1.0`、`description`（已加引号避免 YAML 冒号解析问题）、`requires_hermes: ">=1.1.1"`、`config_schema` 两项（`project_roots` list 默认 `[]`；`workflow_enabled` bool 默认 `true`，均带 `description`） |
| `__init__.py` | 98 | SDK 插件入口：`plugin = Plugin()`（**无 legacy `register(ctx)`**）；`plugin.skill("workflow", "skill/SKILL.md")`；`plugin.system_prompt_section("hermes-code-agent.workflow", _render_workflow_section, max_chars=1200)`；纯函数 `_real_dir` / `_normalized_roots` / `_is_within_roots` / `_read_setting` / `_render_workflow_section` |
| `skill/SKILL.md` | 32 | 捆绑 Skill：frontmatter `name: workflow` + `description`；正文：理解/计划/小步改/用项目已有测试-lint-构建验证/修复真实失败/如实汇报；可选 `.hermes/code-agent/` 任务记录（仅模型按需写）；不重复 Hermes 原生 `/plan`、verify、auto-lint、checkpoints |
| `tests/test_plugin.py` | 201 | 单元测试（stub `hermes_sdk`）：声明检查 + 路径匹配/配置/渲染 13 组用例 |
| `tests/test_sdk_compat.py` | 71 | 真实 `hermes_sdk` 兼容测试（不可导入时自动 skip）：`plugin` 为 `hermes_sdk.Plugin`、无 legacy `register`、`Skill.resolve` 在包内、`SystemPromptSection` id/max_chars、`PromptSession` 含 `cwd`、renderer 空匹配返回 `""` |
| `.gitignore` | 2 | `__pycache__/`、`*.pyc` |
| `README.md` | 修改 | 状态改为「阶段二最小 SDK 插件已实现（v0.1.0），尚未真实运行验证」；新增「文件」小节 |

无 `plugin.setup`/`on_cleanup`（插件无状态、无线程/子进程/文件写入，确无必要）；无额外 hooks、无 CLI/斜杠命令、无网络/DB/全局配置写入。

## 2. 使用的 SDK 公开 API（对照阶段 1.1 报告）

- `from hermes_sdk import Plugin`；模块级 `plugin = Plugin()`（SDK 识别条件：无 legacy `register`）。
- `plugin.skill(name, path, description="")`：`name="workflow"`，`path="skill/SKILL.md"`（包内相对路径，符合 `Skill.resolve` 校验）。
- `plugin.system_prompt_section(id, content, *, max_chars=...)`：`id="hermes-code-agent.workflow"`，`content` 为同步 renderer `(session, services) -> str`（SDK `_renderer` 因第二个必需位置参数而注入 `services`），`max_chars=1200`。
- 配置读取：`services.settings.get(key, default)`（只在 renderer 内读；不调用 `set`）。
- 未使用 `ctx.session_cwd()`；cwd 取 `session.cwd`（SDK `PromptSession.cwd`）。

## 3. 配置读取与路径匹配逻辑

- `_read_setting(services, key, default)`：`services.settings.get(key, default)`；返回 `None` 视为未设置（取默认）；任何异常 → 返回默认（renderer 绝不抛错）。
- `workflow_enabled`：默认 `True`；**仅当值为布尔 `True` 才启用**（`False`/字符串/数字等非 True 一律返回空串，fail-closed 不刷屏）。
- `project_roots`：必须是 `list/tuple`；非列表 → 视为空。每个条目：必须是 `str` 且非空、经 `expanduser` 后必须是**绝对路径**（相对路径条目忽略）、`realpath(abspath(...))` 规范化、必须 `isdir`（不存在的目录忽略）、去重。保留原顺序。
- cwd：取 `session.cwd`；必须是非空绝对路径且存在（`realpath` 后 `isdir`），否则不匹配（相对/缺失/不存在 cwd → 空串）。
- 归属判定：`os.path.commonpath((cwd, root)) == root`（两边先 `realpath` + `normcase`）；不是字符串前缀比较——`/work/app` 不匹配 `/work/application`；`..`/尾部斜杠/符号链接均经 `realpath` 归一（符号链接 cwd 解析到真实根后匹配）；Windows 跨盘 `ValueError` 视为不匹配。
- 输出：匹配且启用 → 常量 `_WORKFLOW_REMINDER`（约 340 字符，4 行：加载 `hermes-code-agent:workflow` skill、先计划/小范围改、用项目命令验证并如实报告）；否则 `""`。

## 4. 测试覆盖与结果

运行环境：仅项目目录内文件；临时目录由 `tempfile.TemporaryDirectory(dir=tests/)` 在 `tests/` 下创建并自动清理；不加载生产插件、不读写生产配置。

| 运行方式 | 结果 |
|---|---|
| `/usr/bin/python3 -m unittest discover -s tests -v`（stub SDK） | **Ran 22 tests — OK (skipped=4)**（4 个真实 SDK 测试因系统 python 无 `pydantic` 自动 skip） |
| Hermes venv python + `PYTHONPATH=<HERMES_REPO>`（真实 `hermes_sdk` 可导入；仅导入公开 SDK 声明模块，不导入 Hermes 运行时代码、不读配置/DB） | **Ran 22 tests — OK**（含 4 个真实 SDK 兼容测试全部通过） |
| YAML 解析（venv ruamel） | `plugin.yaml` 解析通过；键 `config_schema, description, name, requires_hermes, version`；schema 两项正确 |

覆盖对应测试要求：① Skill 注册声明与路径（`test_skill_declared_with_existing_relative_path`、`test_skill_declaration_resolves_inside_package`）；② 启用时提示内容（`test_enabled_and_cwd_equals_root` 断言含 `hermes-code-agent` 与 `hermes-code-agent:workflow`）；③ 关闭时 `""`；④ cwd=根；⑤ cwd=子目录；⑥ 不匹配；⑦ 前缀相似 `/app` vs `/application` 不匹配；⑧ 多根匹配任一；⑨ 空配置/无效项（非列表、相对路径、不存在目录、非字符串）；⑩ 缺键默认（`project_roots` 缺 → 空；`workflow_enabled` 缺 → 启用）。另含：`..`/尾斜杠/符号链接归一、相对/缺失/不存在 cwd、`settings.get` 抛异常兜底、无 legacy `register`、仅声明 1 skill + 1 section。

**区分**：上述均为本地单元/声明测试（stub 或真实 SDK 声明层），**不是真实 Hermes 运行验证**（未激活插件、未渲染真实会话 prompt、未走 `plugins install`）。

## 5. SDK beta 兼容风险

- `hermes_sdk.API_VERSION == "0.1.0-beta"`；`Plugin.skill` / `Plugin.system_prompt_section` / `PromptSession.cwd` / `services.settings.get` 均按 v1.1.1 源码核对并在真实 SDK 下通过声明测试；**beta 状态不作长期兼容保证**，升级 Hermes 后需按实际版本重跑 `tests/test_sdk_compat.py` 并复核源码。
- 已知依赖点：`plugin.system_prompt_section` 的 renderer 第二参数须为必需位置参数才会收到 `services`（`plugin_sdk/surface.py:_renderer` 规则）；若未来 SDK 改参数约定，renderer 将收不到 `services` → 本代码 `_read_setting` 会返回默认（`project_roots=[]`）→ 输出空串（降级为不提醒，不会抛错）。
- SDK 内部把 section 注册经 `ctx.register_prompt_renderer` → `register_system_prompt_section(position="after_memory")`（阶段 1.1 核实），若未来变更，行为同上游。

## 6. 未完成 / 未做事项

- 未做：真实 Hermes 插件生命周期验证（install/enable/disable/remove、`plugins validate`、`plugins manifest --check`）、真实会话 prompt 渲染与 `PromptSession.cwd` 取值验证、SDK 插件卸载注销路径实测——均留待阶段 4（另行审批）。
- 未增加任何 v2.0 范围外功能；未添加 `plugin.setup`/`on_cleanup`（无资源可清理）。
- 说明：`plugin.yaml` 的 `config_schema` 使用单段键（F-06 已实测）；`description` 字段含冒号已加引号（本地 YAML 解析验证通过）。

## 7. Git 变更（相对阶段二开始前 `f5658b5`）

新增（未提交时状态）：`plugin.yaml`、`__init__.py`、`skill/SKILL.md`、`tests/test_plugin.py`、`tests/test_sdk_compat.py`、`.gitignore`、`docs/REPORT-PHASE2-IMPLEMENTATION.md`；修改：`README.md`（状态 + 文件小节）。无删除、无对既有提交的改写。提交方式：本地 commit，**未 push**。

## 8. 安装/启用/禁用/卸载流程（是否仍符合官方机制）

- 仍是官方插件：`hermes plugins install <owner/repo 或 file://<REPO>> --no-deps` → `hermes plugins enable hermes-code-agent`；配置在 `plugins.entries.hermes-code-agent.settings`；卸载 `hermes plugins disable hermes-code-agent` → `hermes plugins remove hermes-code-agent`（T0/T1、宿主更新锁边界见 REPORT-04/05；本插件无 `plugin-data`、无线程/子进程，卸载无需额外清理）。
- SDK 插件同样通过 `plugin.yaml` + `__init__.py` 被发现，`hermes plugins remove` 删除目录/元数据/配置条目（阶段 1.1 核实 `_declaration` 路径；实际 SDK 插件卸载未运行验证，留阶段 4）。

## 9. 必须留待真实运行验证的事项

1. `hermes plugins validate`（含 `--require-sdk`）与 `hermes plugins manifest --check` 对新清单/声明的实际输出。
2. `plugins install file://… --no-deps` → `enable` 后：`plugin.skill` 是否在 `skills_list`/`<available_skills>` 以 `hermes-code-agent:workflow` 出现、`skill_view` 可加载。
3. 真实会话中 `system_prompt_section` 是否按 `PromptSession.cwd` 正确启用/为空（含 gateway 多会话 cwd 来源、section 冻结与重建行为）。
4. `services.settings.get` 在真实配置 `plugins.entries.hermes-code-agent.settings` 下读到 `project_roots`/`workflow_enabled`（含 `hermes plugins config` 写入后的类型）。
5. SDK 插件 `disable`/`remove` 的运行时注销（T1 reload/重启后 section 与 skill 消失）。
