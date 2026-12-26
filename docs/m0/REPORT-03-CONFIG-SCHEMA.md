# M0 阶段报告 03 —— #12 `config_schema` 离线校验规则

- 日期：2026-12-25（CST）
- 授权：仅 #12（#13、E-1/E-1b、M1、实现代码未授权）；venv runner + 临时 HERMES_HOME（`<T>/home`）+ 临时探针插件 `m0-cfg`（`plugin.yaml` + 记录 `ctx.get_config` 的 `register`），无实现代码。
- 同批还补齐了 v1.19 的 F-05 设计缺口（见仓库 `docs/PLAN.md` §28、`docs/DESIGN-DRAFT.md`），不影响本项结论。

## R-14 环境

- runner：已提交 venv `/vol1/hermes/installs/2eae3202f9315954/environments/980048d9a6a540f482c60e7e1b8b1e4f/venv/bin/python -I` + `runpy` 调 `hermes_cli.main`；`HERMES_HOME=<T>/home`。
- 探针：`m0-cfg`（`config_schema` 多种写法；`register(ctx)` 把 `ctx.get_config(...)` 结果写文件后 `return None`）。`hermes plugins validate <T>/plug`（离线，无进程启动）。

## R-15 合法/非法 `config_schema` 清单校验（`plugins validate`）

合法（**通过**）：
- 扁平点号键 + 各类型：`workflow.enabled: bool`、`workflow.level: str, choices: [remind,strong,off]`、`autotest.commands: dict`、`autotest.timeout_seconds: int`、`ratio: float`、`items: list`、`token: secret` → `Valid`（config schema 检查通过，整体 `Validation passed.`）。
- 类型别名：`string/integer/number/boolean/array/object/secret` → `✓ config schema — shape valid`。
- 接受类型全集（来自拒绝信息）：`array/bool/boolean/dict/float/int/integer/list/number/object/secret/str/string`。

非法（**全部被拒且报错可定位**，证据为 validate 输出）：
| 写法 | 输出 |
|---|---|
| `a: {type: mapping}`（未知类型） | `✗ config schema — config_schema.a: type must be one of array/bool/boolean/dict/float/int/integer/list/number/object/secret/str/string` |
| `a: {type: str, required: "yes"}` | `✗ config schema — config_schema.a: required must be a boolean` |
| `a: str`（spec 非 mapping） | `✗ config schema — config_schema.a: must be a mapping (e.g. {type: str})` |
| `config_schema: [a, b]`（非 mapping） | `✗ config schema — config_schema: must be a mapping of key -> spec` |
| JSON-Schema 嵌套写法 `config_schema: {type: object, properties: {...}}` | `✗ config schema — config_schema.type: must be a mapping (e.g. {type: str})`（说明文档里的「dict 类型 / `type: object` 表示嵌套子配置」不要写成 JSON-Schema 风格；schema 是「键 → spec」一层映射） |

结论：**通过**（文档声明与实际接受类型一致；`dict` 类型声明合法）。

## R-16 【发现 F-06】点号 schema 键与 settings 存储结构互相错位

Hermes v1.1.1 实际行为（源码）：
- `ctx.get_config(key)` 与 `save_plugin_setting()` 把 `a.b` 按 `.` 拆段**嵌套**读/写（`hermes_cli/plugins_state.py:24-39` `_plugin_relative_segments`、`_nested_plugin_value`：`plugins.py:541-566`、`plugins_state.py:316-334`）。
- `validate_config_schema()` 用**字面条目键**查 settings：`skey not in settings` / `settings[skey]`（`hermes_cli/plugins_manifest.py:262-288`）。
- 加载期 `_validate_plugin_config_schema()` 只 WARNING、不阻断（`hermes_cli/plugins_loader.py:755-774`）。

实测（真实 `discover_plugins(force=True)` + `plugins.enabled: [m0-cfg]`，schema 键为点号 `workflow.enabled` 等）：

| settings 布局（`plugins.entries.m0-cfg.settings`） | `ctx.get_config("workflow.enabled")` | `validate_config_schema` |
|---|---|---|
| **嵌套** `workflow: {enabled: false, ...}`、`autotest: {timeout_seconds: "abc"}`、`must: {have: "x"}`（即 `set_config`/Desktop 实际写入形式） | 正常读到：`false`、`strong`、`commands={"p_1": [...]}`、`must.have="x"` | **错位**：`timeout_seconds: "abc"` 类型错误**无警告**（漏报）；`must.have` 明明已设却警告 `...must.have is required by the plugin's config_schema but is not set`（误报） |
| **扁平** `"workflow.enabled": false`、`"autotest.timeout_seconds": "abc"` | **全部读不到**（全部返回 default） | 正常：`... autotest.timeout_seconds should be int (got str)`、`must.have should be str (got int)` |

直接调用 `validate_config_schema(plugin_id, schema, settings)` 复核：`nested` → 只有一条误报 required；`flat` → 三条类型/必需警告；`{}` → 一条 required。源码与实测一致。

**含义（F-06 设计决策，需评审）**：v0.1 配置表不能同时使用「点号键名 + 嵌套 settings 写入」。可选方向（实测支撑）：
1. **配置键改成单段名**（如 `workflow_enabled`、`autotest_timeout_seconds`）：`get_config("workflow_enabled")` 与 `validate_config_schema` 都按顶层字面键工作 → 两端一致、类型/required 都生效；
2. **分组 dict 键**（如 `autotest: {type: dict, default: {...}}`）：顶层类型校验有效、`get_config("autotest.timeout_seconds")` 能读嵌套，但**组内字段类型不校验**、`choices` 不生效；
3. 继续用点号键：类型/required 校验形同虚设（或误报）——不建议。
另外 `choices` **仅用于 UI 下拉**，不做值校验：实测 `h="NOT_A_CHOICE"`（choices `[x,y]`）无任何警告；`secret` 类型按 `str` 校验（给 `int` 会警告 `should be secret (got int)`）。

## R-17 其他观察

- `plugins doctor <path>` 运行在它自己的临时 HERMES_HOME 里、**不读取当前 HERMES_HOME 的 settings**（doctor 中探针 `get_config` 全部得 `<DEFAULT>`）；要测配置读取需真实加载路径（`discover_plugins` 或 `plugins.enable`）。
- 未验证（本项范围之外，标记）：Desktop 设置表单对 schema 的渲染/保存、终端 `hermes plugins config` 编辑器、`plugins.isolation: host` 下 `get_config` 是否同样生效。

## R-18 清理与真实环境复核

- 删除 `<T>`；真实 `config.yaml` sha256 `6dc080e4…`、`.env` sha256 `a21f5227…`、`projects.db` mtime 1798170315、`gateway.pid` mtime 1798177777、`gateway.sock` mtime 1798177782、`plugins/` 与 `plugin-data/` 列表均与基线一致；gateway 17835 存活。
- 未读取 `projects.db`/`state.db` 内容；未写实现代码；未改 Hermes 核心。

## 结论与待评审

- **M0 #12：通过**（schema 清单、类型/别名、非法写法拒绝与报错均实测）。
- **F-06（设计决策）**：PLAN §7 的配置键/`DESIGN` 状态若要被 `config_schema` 校验并同时被 `ctx.get_config("a.b")` 读取，必须改为单段键（方案 1）或以 dict 组键（方案 2，放弃组内校验）；当前「点号键 + config_schema」组合不成立，需在 M1 前裁决并改 PLAN 配置表。`choices` 不可当校验用、`secret` 只校验 str 也需写进文档。
- 按授权边界在此停止；#13、#16… 等未授权项未做。
