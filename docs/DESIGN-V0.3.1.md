# hermes-code-agent v0.3.1 设计说明（Hermes v1.1.2 兼容修订）

## 范围

v0.3.1 是**纯文本/文档兼容修订**：不改动激活逻辑、配置 schema、系统提示 section、`__init__.py` 提醒文本与 Skill 主流程；仅修正 v1.1.2 中已失效的能力描述，并补入 v1.1.2 新能力的条件性说明。

## Hermes v1.1.2 变更对本插件的影响

1. **移除的键**：`delegation.max_cost_usd_per_call` 与 `delegation.max_tasks_per_call` 在 v1.1.2 已移除；v0.3.0 文档中的相关推荐已删除。v1.1.2 可用成本旋钮为 `delegation.max_iterations`、`oneshot_max_children`、`max_concurrent_children`、`child_timeout_seconds`、`max_summary_chars`，子 Agent 成本汇总到父 `session_estimated_cost_usd`；**无美元费用硬上限、无跨调用预算**。
2. **新增工作区隔离（可选）**：`delegation.worktree_isolation`（默认关闭，仅 git + local terminal backend，非 git 或其他后端静默退化）为每个子 Agent 创建独立 git worktree。它是**工作区隔离，不是工具级只读或 OS 沙箱**；本插件不开启也不要求该全局配置。
3. **新增 `checks` 回执**：子 Agent 结果可携带 `checks.runs[].passed && current` 与 `files_changed`。Skill 与 `handoff-format.md` 新增规则：仅信任 `passed && current` 的检查，缺失/未验证/失败/过期时由主 Agent 复跑。
4. **压缩后 prompt refresh**：v1.1.2 在部分压缩路径请求下一回合重建提示词，插件 section 按当前 cwd 重新渲染，激活状态更稳。
5. **未解除的限制**：`hermes_sdk` 与插件公开 API 无变化；仍无会话级 `project_id`、无 per-task `model`/`toolsets`、无工具级只读、无 OS 沙箱、无跨调用美元预算。因此 v0.3.0 的研究结论与「cwd 条件激活」边界继续成立。

## 兼容性

- 与 v0.3.0 安装目录完全兼容：同样 10 个运行文件、同样两项配置、同样 591 字符提醒（≤1200）。
- 与 v0.2.0 生产实例兼容：已 pin 的 v0.2.0 不受影响；升级需单独操作。
- Hermes `>= 1.1.1`；v1.1.1 上所有新描述均为条件性说明（明确写出 v1.1.2 才有），不会声称存在未提供的能力。
