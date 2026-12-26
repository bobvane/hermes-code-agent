# hermes-code-agent

一个为 Hermes Agent 做的**软件工程工作流增强层**（纯插件）：把 Hermes 已有的编程能力（`/plan`、auto-lint、`hermes verify`、AGENTS.md 分层注入、checkpoints、`delegate_task`）串成默认工作流。以 Claude Code 等领先开源编程客户端的规矩为蓝本。

**已知边界（卸载 / 运维）**：
- 卸载分两步：`plugins remove` 只完成磁盘卸载（目录/元数据/配置）；运行中 gateway 的旧模块要等 `disable`→`enable` 触发的 reload、显式 `reload-plugins` 或 gateway 重启后才卸载并执行 `on_unload`——「零残留」以此时点为准，不承诺 remove 返回即运行时零残留。Hermes 宿主的 `cache/plugin-update-locks/<id>.lock`（更新互斥锁）不由插件删除；首次 `plugins enable` 可能触发 Hermes 依赖同步与默认插件下载（需外网；`--no-deps` 只跳过插件自身依赖，不跳过 Hermes 自身依赖同步）；运行中 gateway 下 `remove` 不立即触发 `on_unload`，旧模块驻留至 reload / 重启。
- 自动验证在 POSIX 上主动终止并回收测试进程组（`setsid()` 逃逸后代不在保证范围）；回收只在插件进程存活期间有保证，提前卸载/禁用时若仍有未回收的 leader，可能在宿主进程存活期间留下 zombie（需重启宿主由内核清理）；「放弃跟踪（abandoned）」不等于已回收，不能据此判零残留；判定进程已消失须比对原进程身份（pid + starttime）并检查整个进程组，不能只看 leader 的 PID 不存在。

**硬约束**：不改 Hermes 核心；只用公开插件接口（另有两项**待批准的只读例外**（都是非公开数据层耦合，需分别批准）：**E-1** 只读 Hermes 的项目绑定数据、**E-1b** 备用只读 `state.db` 会话行，均用于判定会话归属，见 PLAN §2/§2.1）；卸载后插件运行组件零残留、不写 Hermes 全局配置与 `plugin-data`；安全优先于自动化、验证必须有证据、插件不能成为新负担。自动验证不是沙箱：只执行用户显式授权的 argv 命令，最小环境（临时 HOME/TMPDIR、不继承 PYTHONPATH 等），超时回收进程组，结果未完成时明确标 `not_run`/`stale`。

## 文档

- [`docs/PLAN.md`](docs/PLAN.md) — 开发计划 v1.26（调研阶段）：定位、约束、决策、里程碑、验收口径。
- [`docs/DESIGN-DRAFT.md`](docs/DESIGN-DRAFT.md) — 设计草稿（M0 后定稿）：模块细节、M0 契约核实清单。


## 状态

调研阶段：计划已吸收多轮外部评审，并按 **Hermes v1.1.1** 复核（见 PLAN §14；计划 v1.26，已吸收 2026-12-25 外部评审）；**尚未编码**。下一步是 M0 契约核实与价值对照（见 PLAN §10 / DESIGN-DRAFT §9）。
