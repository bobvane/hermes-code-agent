# 阶段报告 —— 轻量化基线调整（Phase 0）

- 日期：2026-12-25（CST）
- 依据：总指挥第一条指令——在项目目录内核对本地状态，并把开发计划收敛到真正需要的范围；**本阶段不碰 宿主 系统与生产 Hermes**。
- 本阶段未运行任何 M0 实验、未创建临时目录/文件（除本报告与文档改写）、未安装/启用插件、未改 Hermes 配置/Gateway/宿主。

## 1. 本地状态核对（只读 + 仓库文档修改）

| 项 | 实际值 |
|---|---|
| 本地仓库 | `<REPO>`，分支 `main` |
| 本地 HEAD（修改前） | `3521711`（环境安全基线记录，内部资料，未公开）；比远端多 1 个本地提交（未 push） |
| 远端 main（`git ls-remote`） | `84289aa`（`docs(m0): 报告 06`，计划 v1.26） |
| 修改前工作区 | 干净（`git status --porcelain` 空） |
| 现有文件 | 仅 `README.md`、`docs/PLAN.md`(80,991 B)、`docs/DESIGN-DRAFT.md`(60,904 B)、`docs/m0/REPORT-01…06`（另有内部环境基线记录）；**无 `plugin.yaml`、无 `__init__.py`、无任何代码/测试** |
| 修改前版本 | PLAN v1.26；M0 清单 50 项；E-1/E-1b 标「待批准」；F-04/F-05/F-06/F-07/F-08/U-03 等已记录 |

## 2. 旧计划审计（为什么收敛）

- **体量**：PLAN 81 KB + DESIGN 61 KB；50 项 M0 契约核实；多轮评审修订记录（§15–§35）。
- **核心偏离**：原计划把「工作流 Skill 扩展」长成了带 **自定义同步测试执行器**（`pre_verify` 内 `Popen`、进程组/超时/回收、临时 HOME/TMPDIR、输出采集、指纹/stale 状态机、attempt 回灌）、**数据库绑定**（E-1 读 `persistence_assembly`/`projects.db`，E-1b 读 `state.db`，均**未批准**）、**后台 leader 回收线程/单飞锁/回收状态机**的平台；这些既与 Hermes 原生 verify/verify_on_stop 能力重叠，也带来 F-05（钩子超时不取消回调）、进程回收、T1 卸载等大量边缘复杂度，**不是当前交付目标（好用的 Skill 插件、安装简单、卸载干净）的必需项**。
- **可删的依据**：M0 证据显示 Hermes v1.1.1 原生已提供：AGENTS.md 注入（REPORT-06）、Skill 机制、`register_system_prompt_section`、`pre_verify`（REPORT-02）、`config_schema` 单段键（REPORT-03）、`plugins install/enable/disable/remove/validate`（REPORT-01/04/05）、`verify_on_stop`/`verify_guidance`（v1.26 §14）。本插件只需要「规则文本 + 按项目启用的一段提示」。

## 3. 收敛决定（v2.0 轻量基线）

**保留（MVP）**
1. 捆绑 Skill `skill/SKILL.md`：工作流规则集（理解→计划→小步改→用项目已有命令真实验证/未验证如实说→汇报），通过公开 `ctx.register_skill(...)` 注册。
2. 轻量纪律提醒：`ctx.register_system_prompt_section("hermes-code-agent.workflow", renderer, position="after_memory", max_chars=...)`；仅当 `workflow_enabled` 且 `ctx.session_cwd()` 位于配置的 `project_roots` 内（含子目录）时输出短提示，否则空串；无 I/O、无子进程。
3. 配置 2 项（单段键，F-06）：`project_roots`（`list[str]`，默认 `[]`）、`workflow_enabled`（`bool`，默认 `true`）；插件只读 `ctx.get_config`，不写配置。

**删除（不再存在于此计划）**
| 删减项 | 理由 |
|---|---|
| E-1 / E-1b 只读数据库 / 会话→项目绑定 | 未批准的非公开数据层耦合；用显式 `project_roots` 前缀匹配替代 |
| 自定义同步测试执行器（`pre_verify`、子进程、进程组回收、临时 HOME/TMPDIR、输出采集、指纹/stale/not_run、attempt 回灌、`max_repair_rounds`） | 与原生 verify 重叠；F-05/进程回收风险高、非 MVP |
| 后台 leader 回收线程、`LeaderRecord` 状态机、`budget_insufficient`、项目单飞锁 | 随执行器删除；插件不再创建子进程/线程 |
| `autotest_*`、`advisor_enabled`、`workflow_level` 等其余配置 | 精简为 2 项 |
| 斜杠命令、CLI 子命令、advisor 体检、`post_message` 通知、`.hermes/code-agent/*.md` 写入逻辑 | 非 MVP 必需，减少代码面/宿主耦合 |
| M0 50 项清单 / A-B-C-D 分类 / Go-No-Go 实验 | 终止；已完成证据保留；实现前仅剩 3 项小确认（§5） |

**原生能力复用对照**（避免重复实现）：AGENTS.md 注入（REPORT-06，不解析/不注入）；Skill 机制（`ctx.register_skill`）；系统提示 section（`plugins_context.py:1244-1276`，`position` 仅 `after_memory`，REPORT-06 证实位于 AGENTS 之后）；`ctx.session_cwd()`（`plugins_context.py:703-706`，cwd 解析链见 REPORT-06）；`config_schema` 单段键（REPORT-03 F-06）；`plugins validate/install/enable/disable/remove` 与 T0/T1 卸载语义、宿主更新锁（REPORT-04/05）；`verify_on_stop`/`verify_guidance` 保持原样不重写。

## 4. 本阶段产出（仅仓库文档）

- 旧版 v1.26 设计稿保留为历史参考（见 `docs/DESIGN-DRAFT.md`）。
- 新计划：`docs/PLAN.md` → **v2.0 轻量基线**（12.3 KB）：目标/验收、范围、删减对照、原生复用、2 项配置、文件布局、安装/卸载、里程碑、风险。
- 新 README（2.4 KB）：做什么/不做什么、2 项配置、安装/卸载命令、已知边界（T0/T1、宿主锁、`--no-deps`、首次 enable 联网副作用）。
- 新增本报告：`docs/REPORT-PHASE0-LIGHTWEIGHT-BASELINE.md`。
- `docs/m0/REPORT-01…06` 保留为证据（不修改）。

## 5. 实现前最小确认（3 项，取代原 50 项 M0）

1. `ctx.register_skill` 真实签名/`skill/SKILL.md` 目录约定；模型可经 skill 列表发现。
2. `ctx.session_cwd()` 在 cli/gateway 会话的返回值（与 REPORT-06 的 `resolve_context_cwd`/`TERMINAL_CWD` 一致性）；`register_system_prompt_section` renderer 收到的 session-info 字段。
3. 新 `plugin.yaml` 过 `hermes plugins validate`；`install → enable → list → disable → remove` 冒烟一次（沿用 REPORT-04/05 方式，执行前先取批准）。

## 6. 需要总指挥确认的事项

1. **激活方式**：接受用 `project_roots` 显式配置（cwd 前缀匹配）替代原「Hermes 项目归属（E-1 数据库）」吗？（推荐接受；否则需重新批准 E-1 或改用其他方案）
2. **Skill 定位**：只随插件捆绑（`ctx.register_skill`）即可，还是同时要能单独作为 skill 安装？MVP 建议只捆绑。
3. **任务记录文件**：MVP 仅由 Skill 指导模型可选维护 `.hermes/code-agent/*.md`（插件不写、不清理），可接受吗？
4. **插件名/ID**：沿用 `hermes-code-agent`（`plugins.entries.hermes-code-agent.settings`）是否可行？（需符合 Hermes 插件名规则）
5. **推送**：本阶段提交只在本地（未 push）；公开仓库发布需单独审批。

## 7. 合规与影响

- 本阶段未触碰 宿主 系统、生产 Hermes 配置/Gateway/Docker/网络、未运行实验、未创建临时目录、未写实现代码。
- 仅修改仓库文档（`README.md`、`docs/PLAN.md`、归档与报告），本地提交，**未 push**。
