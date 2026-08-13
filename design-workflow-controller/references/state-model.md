# V0.2 状态模型与审计规则

## 事实分层

`workflow-state.json` 只保存机器可校验字段；Markdown 保存目标、理由、设计内容、结论和审批说明。总控台的状态表、依赖表和待登记/待审批表是 JSON 投影，只能更新三个 `AUTO` 标记区块。

V0.2 新增机器边界：P00 交接来源、一级专项载体、审批位置、是否生图和必需 Skill。审计脚本仍接受 V0.1，但 V0.1 不具备这些强校验。

## 状态

使用 `draft`、`ready`、`in_progress`、`awaiting_approval`、`completed`、`paused`、`rework`、`cancelled`、`skipped`。

常规转换：`draft → ready → in_progress → completed`。V0.2 中实质审批发生在专项对话：项目负责人确认后，在总控同步前 JSON 可暂时保持 `in_progress`；总控登记时直接进入 `completed`。`awaiting_approval` 仅用于尚未采用专项内审批的 V0.1 项目或特殊总控审批任务。

依赖只有在 `completed` 或经批准 `skipped` 时满足。

## 顶层和 P00

顶层包含 `schema_version`、`project`、`tasks`、`approvals`、`returns`、`deliverables`、`baseline_entries`、`status_ledger` 和 `closure`。

V0.2 的 `project.intake`：

- `mode`：`required` 或 `skipped`。
- `status`：`approved` 或 `skipped`（总控初始化时 P00 已完成或已明确跳过）。
- `thread_id`：P00 用户可见 thread_id；跳过时为 `null`。
- `handoff_path`：相对项目根的交接包路径；跳过时为 `null`。
- `approval_id`：总控登记的 P00 审批 ID，可在初始化后补写。

总控台不得重新读取 P00 所处理的原始重资料。

## 任务字段

每个 V0.2 任务至少包含：

- 基础：`id`、`name`、`status`、`round`、`priority`、`stage`、`dependencies`。
- 路径：`task_request_path`、`task_brief_path`、`return_path`、`deliverable_index_path`。
- 载体：`execution_mode: visible_thread`、`specialist_thread_kind: user_visible`、`specialist_thread_id`、`review_location: specialist_thread`。
- 能力：`produces_images`、`required_skills`。`produces_images: true` 时必须包含 `imagegen`。
- 引用：`approval_ids`、`deliverable_ids`。
- `resource_budget`、`write_contract`、`replaces`、`split_from`、`merged_from`、`checkpoint`、`status_updated_at`。

`draft`/`ready` 时 thread_id 可以为空；`in_progress`、`rework`、`completed` 时必须是真实 Codex thread UUID。内部子代理的任务名或内部路径不合法。

## 审批与一次确认

审批记录包含 `id`、`subject_type`、`task_id`、`round`、`item`、`status`、`decision`、`impact`、`decided_by`、`decided_at`、`origin`、`source_thread_id`、`source_turn_id`、`evidence_path`。

- P00：`subject_type: intake`，`task_id: null`。
- 任务书/管理审批：`origin: controller`。
- 成果实质审批：`subject_type: task`、`origin: specialist_thread`，来源 thread_id 必须等于任务的用户可见 thread_id。

V0.2 任务进入 `completed` 时，必须引用至少一个有效的 `specialist_thread` 成果审批。总控台登记此证据，不重复要求项目负责人审批。

## 回传、成果和基线

回传至少包含 `id`、`task_id`、`round`、`path`、`status`、`created_at`。同任务同轮只能有一个 `accepted` 回传。正式回传 Markdown 必须记录专项内项目负责人确认依据。

成果包含 `id`、`task_id`、`version`、`path`、`status`、`approval_id`；正式成果必须有版本和有效批准。

基线条目包含 `id`、`version`、`source_kind`、`source_task_id`、`approval_id`、`summary`、`path`、`created_at`。`source_kind` 为 `task` 时必须引用任务；为 `intake` 时 task_id 为空且审批 subject_type 为 intake。

所有 JSON 路径相对项目根，空值使用 `null`，未知内容不伪造。

## 任务图变更

- 插单使用新永久 ID。
- 拆分写 `split_from`，父子不得交付同一正式成果。
- 合并创建新任务并写 `merged_from`。
- 替代写 `replaces`，不复用旧 ID。
- 依赖变化先说明对任务书和下游的影响，再经项目负责人批准。

## 审计重点

1. 重复任务、审批、回传、成果和基线 ID。
2. 断裂/循环依赖和越级启动。
3. V0.2 一级专项不是 `visible_thread/user_visible`，或使用非 UUID 子代理标识。
4. 图片任务未声明 `imagegen`。
5. 完成任务缺少专项内一次审批证据，或审批来自错误 thread。
6. 重复 accepted 回传、未审批基线、正式成果版本不明。
7. 路径逃逸/失效、状态账本漂移和独占写入冲突。

错误阻止启动、登记或收尾；警告需人工确认。每次修改按：读现状 → 最小变更 → 写 JSON/Markdown → 审计 → 渲染 → 再审计 → 读回。
