# hermes-code-agent

给 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 的**轻量软件工程工作流插件**：一个捆绑 Skill + 一段按项目目录条件注入的系统提示激活指针。只用 Hermes 官方插件与 Skill 机制；不改 Hermes 核心、不注册 Hook、不启动后台服务、不执行命令、不访问网络或数据库。

| 项目 | 值 |
|---|---|
| 当前版本 | `0.3.7` |
| 要求 Hermes | `>= 1.1.1`（已在 v1.1.1 / v1.1.2 / v1.1.3 验证） |
| 运行文件 | 13 个（3 个入口 + 10 份 `references/` 契约） |
| 系统提示开销 | 仅在匹配项目目录时注入 301 字符（渲染后）激活指针；普通对话 0 字符 |
| 额外 Python 依赖 | 无 |
| 许可证 | [MIT](LICENSE) |

---

## 设计定位

**做什么**：在项目开发会话中，让主 Agent 遵循一套可裁剪的工程纪律——先理解再编辑、规格与约束前置、真实验证、根因调试、按需独立评审与如实汇报；在值得付出额外 token 的检查点才考虑委派专家子 Agent。

**不做什么**：不接管 Hermes 原生身份或全局配置，不创建第二套项目识别规则，不自动跑测试/构建，不自动合并或部署，不做 OS 级权限隔离。普通对话（cwd 不在 `project_roots` 内）完全保持 Hermes 原有行为，不产生额外 token 成本。

---

## 工作原理

插件入口 `plugin/__init__.py` 只声明两件事：

1. `plugin.skill("workflow", "skill/SKILL.md")` —— 注册 `hermes-code-agent:workflow` Skill。
2. `plugin.system_prompt_section("hermes-code-agent.workflow", ...)` —— 仅当 `workflow_enabled: true` 且会话 `cwd` 位于 `project_roots` 某项目目录（含子目录）内时，注入 301 字符激活声明；其他情况返回空字符串。

激活声明只负责「告知已启用 + 指向 `skill_view("hermes-code-agent:workflow")` + 默认单 Agent / 授权按轮边界」。详细工作流、L0–L3 分级与专家契约放在 Skill 正文与 `references/` 中按需加载（三层上下文预算），避免每轮常驻大段提示词。

系统提示 section 在会话首次构建时渲染并按会话缓存（Hermes 原生行为）；提示被重建时才会重新判断，仅会话中改变 cwd 不保证触发重建。

---

## 工作流与风险分级

Skill 正文包含六部分决策规则：

| 阶段 | 要点 |
|---|---|
| 1. 理解项目 | 先摸清结构、约定、调用方与测试，而不只是读当前任务涉及的文件 |
| 2. 计划与范围 | 目标复述、一次一问、一句话规格（目标/非目标/可证伪完成判据）、约束一次定死 |
| 3. 影响面与小步修改 | 追踪跨文件引用，最小 diff，一小片一小片落地 |
| 4. 真实验证与回归 | 间接证据不算数；可证伪协议 + Proof bar + 实际运行结果 |
| 5. 根因 Debug | 先复现，先怀疑观测方法，两次修复失败先检验共用前提，再最小修复 |
| 6. Review 与汇报 | 对抗式检查 diff，交付写清 Testing / Risk / **How to undo** 与决策原则归因 |

按变更风险缩放流程开销，L0/L1 刻意保持轻量：

| 级别 | 典型改动 | 流程开销 |
|---|---|---|
| L0 | 只读问答、查找信息 | 直接回答，无额外流程 |
| L1 | 单文件、低风险小改 | 自审 diff + 相应检查，无需委派 |
| L2 | 跨文件、中等影响 | 规格前置、影响面追踪、按需独立评审 |
| L3 | 高风险/大范围/安全敏感 | 规格与约束、检查点门、按 diff 规模选 0–2 位独立评审者、交付三问 |

---

## 委派与专家契约

**默认单 Agent**。仅在四个检查点且预期收益超过额外 token 成本时才考虑委派：重大决策前、同一问题两次真实修复失败后、宣布完成前、用户明确要求。风险等级由变更内容与触及路径决定，不因执行者是 Agent 而降级。

`plugin/skill/references/` 提供 10 份按需加载的契约：

| 文件 | 用途 |
|---|---|
| `delegation-policy.md` | L0–L3 风险矩阵、检查点门、评审人数分级、独立评审硬隔离、评审收敛 |
| `handoff-format.md` | 子 Agent 交接格式、可证伪验证协议、Lead Judgment、Finding 三分类与证据格式 |
| `quality-gates.md` | 发布质量闸门、Skill 撰写自检、源头修复、可选盲测与事故回归检查集 |
| `verification-proof-bar.md` | UI/设备/行为验证的证明标准与 Hermes 原生工具映射 |
| `roles/explorer.md` | 只读代码探索（复杂问题 2–4 个不重叠角度、端到端无含糊） |
| `roles/developer.md` | 最小改动实现、The Algorithm、产物核证、绝对路径契约读取 |
| `roles/reviewer-correctness.md` | 正确性/安全评审：意图、镜头、`PASS \| CONTESTED \| REJECT`、安全证据规则 |
| `roles/reviewer-quality.md` | 有序五步质量闸门（高危早拒）、架构六镜头、Finding 三分类 |
| `roles/compatibility-auditor.md` | **按需**仓库兼容性审计（确定性扫描/启动/验证循环/文档可靠性四分片） |
| `roles/planner.md` | **按需** L3「只拆任务/分配/汇总，不写代码」主管契约 |

关键机制：

- **独立评审硬隔离**：评审者只收草稿/目标/SHA 与显式上下文，不传父会话历史、审议过程或先前发现；每个评审者新任务、不 resume；等齐再综合；读不到必需文件返回 `INCOMPLETE`（不是 PASS），主 Agent 不得代替模拟评审。
- **评审收敛**：同一改动评审最多 3 轮；第 2 轮起只审新 diff；不重复已提 finding；标出 bug 类别并一次修全类。
- **Finding 三分类**：`Important | Nit | Pre-existing` 附 `file:line`；纯风格/诊断/清理类不阻断并直接丢弃；Pre-existing 不归责本次改动；摘要以数量开头，零条直说 `Nothing to fix`；主 Agent 给出 **Lead Judgment**（逐条 accept/reject 并点出误报）。

---

## 验证与证据体系

三层证据链逐层收紧，**后者不能替代前者，前者也不足以证明后者**：

1. **检查回执**：Hermes v1.1.2+ 子 Agent `checks.runs[].passed && current` —— 证明命令在最后一次编辑后跑过。
2. **可证伪协议**：Claim / Baseline / Treatment / Delta / `VERIFIED | NOT VERIFIED | INCONCLUSIVE` —— 用同一命令与前/后对比证明具体差异；`INCONCLUSIVE` 不算通过。
3. **Proof bar**（`verification-proof-bar.md`）：面向 UI/设备/行为改动——真实用户路径、触发与稳定终态同录、副作用证据（DOM/截图/日志/文件/重载往返）、健康检查与隔离运行、success/cancel/error/empty/persistence 路径覆盖、L3 有界破坏性场景；优先 Hermes 原生 `browser_exec` / `desktop_preview` / `computer_use` / ADB。

**间接证据黑名单**：文件修改时间、自我报告、缓存输出、「能编译通过」都不算数。检查失败或结果反直觉时先核验观测方法，再怀疑系统。大产物（截图/trace/日志）写文件并返回路径 + 一句语义摘要，不内联原始数据流。

---

## 授权与安全边界

- **授权不跨轮继承**：部署、合并、强推、数据删除、外部消息、配置/服务变更的批准只对当前轮有效。
- **审批绑定具体提交**：上述批准覆盖当时那个具体 commit/SHA；产生新提交须重新授权。AI 自检或子 Agent 通过不等于所有者批准；发起任务者对结果负责。
- **信任档位（提示词描述）**：可逆低风险按项目常规推进；高风险/不可逆动作默认手动档，须当前轮明确授权。
- **高风险安全发现**：需隔离复现路径与人工核验；未复现不判误报、复现成功不等于可利用；不对生产/敏感数据/内网跑攻击载荷，不自动修补或作为合并门禁。
- **不是安全沙箱**：「只读」角色契约是**提示词约束，不是工具级只读权限**。Hermes 默认后端没有 per-task `model`/`toolsets`，`file` 工具集同时包含读写，也没有 OS 级沙箱；`project_roots` 的过宽目录保护只是误配置护栏。v1.1.2+ 的可选 `delegation.worktree_isolation`（默认关闭，仅 git + 本地后端）提供工作区隔离，仍非工具级只读。
- **成本旋钮**：Hermes v1.1.2 已移除 `delegation.max_cost_usd_per_call`；可用 `delegation.max_iterations` / `oneshot_max_children` / `max_concurrent_children` / `child_timeout_seconds` / `max_summary_chars`，无美元硬上限与跨调用预算。

---

## 安装

```bash
hermes plugins install bobvane/hermes-code-agent/plugin --no-deps
hermes plugins enable hermes-code-agent
hermes plugins config hermes-code-agent
```

插件包位于仓库 `plugin/` 子目录；安装器只获取该子目录。Skill 加载时 Hermes 注入 `[Skill directory: <绝对路径>]`；角色契约以绝对路径指针传给子 Agent，不内联大段文本。

`--no-deps` 只跳过插件自身依赖（本插件无额外 Python 依赖）；全新 `HERMES_HOME` 首次运行或首次 `enable` 时，Hermes 宿主可能准备自身运行依赖并安装默认插件，需要网络且耗时较长，这属于宿主行为。

## 配置

配置保存在 `plugins.entries.hermes-code-agent.settings`：

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `project_roots` | `list[str]` | `[]` | 具体项目目录的绝对路径列表；cwd 等于或位于某项之下（含子目录）时启用激活指针；空列表 = 不启用 |
| `workflow_enabled` | `bool` | `true` | 是否注入激活指针（关闭后仍可手动 `skill_view("hermes-code-agent:workflow")` 加载 Skill） |

```yaml
plugins:
  entries:
    hermes-code-agent:
      settings:
        project_roots:
          - /path/to/project
          - /another/project
        workflow_enabled: true
```

### 路径匹配规则

- `project_roots` 每项必须是**存在的绝对路径目录**；相对路径、空字符串、不存在目录、非字符串项会被忽略。
- 归一处理：`expanduser` / `abspath` / `realpath` / `normcase`（`..`、尾斜杠、符号链接按真实路径处理）；使用 `os.path.commonpath` 路径边界判断，**不是字符串前缀匹配**（`/work/app` 不匹配 `/work/application`）。
- **过宽目录保护**：`/`、顶层目录（`/data`、`/home`、`/tmp`）、`$HOME` 及其祖先会被忽略；请填具体项目目录。这不是安全边界。
- `workflow_enabled` 仅布尔 `true` 启用，其他类型按未启用处理，不抛错、不影响会话。

### 与 Hermes 原生能力配合

Skill 按条件引用 Hermes 现有技能：`systematic-debugging`、`requesting-code-review`、`test-driven-development`、`codebase-inspection`，以及 `/plan`、`todo_list`、`search_files`、`delegate_task`。技能名称以当前环境实际可用为准，加载失败时回退内置简化步骤，不会因此停止工作，也不会声称使用了未加载的技能。插件不替用户开启 `agent.verify_on_stop`（默认 `false`），需要时可在 Hermes 配置或环境变量 `HERMES_VERIFY_ON_STOP` 自行启用。

## 禁用与卸载

```bash
hermes plugins disable hermes-code-agent
hermes plugins remove hermes-code-agent
```

- `disable` 移出启用列表，保留文件与配置。
- `remove` 删除插件目录、安装元数据条目与该插件配置条目，不动其他插件或目录外用户文件。
- **运行中卸载**：`remove` 完成磁盘卸载后，运行中的 Gateway 仍需重新加载插件（重启 Gateway 或触发 `reload-plugins`）才完全卸载内存中的旧模块。
- 插件无后台线程/子进程/临时目录，不写 `plugin-data`；Hermes 宿主的 `cache/plugin-update-locks/<id>.lock` 不由插件删除。

---

## 验证状态与版本演进

**当前验证**：55 项单元测试（`tests/`，含真实 `hermes_sdk` 兼容检查）通过；隔离 `HERMES_HOME` 在 Hermes v1.1.3 上完成安装、启用、`skill_view` 读取 10 份参考文件、301 字符激活指针与 cwd 边界、`disable`、`remove` 及清理验证；生产环境以 pinned revision 部署并验收。

**尚未验证**：完整交互会话中的委派收益与 token 成本、提示冻结/重建后的 Skill 契约实际表现、跨模型 CLI 强制评审。`hermes_sdk` 仍为 `0.1.0-beta`，升级 Hermes 后需重新验证。`tests/` 属于仓库根的开发测试，不随公开插件包分发。

| 版本 | 主要变化 |
|---|---|
| `0.1.0`–`0.2.0` | 基础激活、配置、SDK 入口与生产部署验证 |
| `0.3.0` | 检查点式委派与专家角色契约（借鉴 `cursor/plugins`） |
| `0.3.1` | Hermes v1.1.2 兼容修订（`checks` 回执、成本旋钮、`worktree_isolation`） |
| `0.3.2` | 可证伪验证协议、授权不跨轮继承、按需兼容性审计角色 |
| `0.3.3` | 意图/镜头/规模分级/Verdict/Lead Judgment、有序五步质量闸门；提醒收敛为 301 字符激活指针 |
| `0.3.4` | 验证 Proof bar、教训结构化优先、Explorer 角度与架构六镜头、按需 L3 Planner |
| `0.3.5` | L2/L3 Spec 前置与约束一次定死、独立评审硬隔离、安全发现人工核验、大产物用引用 |
| `0.3.6` | 目标复述与一次一问、观测方法优先、共用前提审计、决策原则归因与 Agent 文本审计 |
| `0.3.7` | 评审收敛（3 轮上限/只审新 diff/按类修全）、Finding 三分类、风险由变更决定与审批绑定提交、交付三问、事故回归检查集 |

设计文档：`docs/DESIGN.md`，以及 `docs/DESIGN-V0.3.0.md`、`docs/DESIGN-V0.3.1.md`、`docs/DESIGN-V0.3.2.md`、`docs/DESIGN-V0.3.3.md`、`docs/DESIGN-V0.3.4.md`、`docs/DESIGN-V0.3.5.md`、`docs/DESIGN-V0.3.6.md`、`docs/DESIGN-V0.3.7.md`。

## 仓库内容

```
plugin/                     # 可安装插件包（13 个运行文件）
  plugin.yaml
  __init__.py
  skill/SKILL.md
  skill/references/         # 10 份按需契约
docs/DESIGN*.md             # 设计与兼容修订说明
tests/                      # 开发与兼容性单元测试（不随插件包分发）
LICENSE                     # MIT
```

## 许可证

[MIT](LICENSE)
