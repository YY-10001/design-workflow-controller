---
name: design-workflow-controller
description: 管理需要项目勘察、多阶段专项、依赖解锁与人工审批的设计生产项目。用于建筑方案、概念文本、分析图、效果图、PPT 等工作，也用于把重资料分析隔离到 P00 可见对话、初始化轻量总控台、创建可与项目负责人持续交互的专项任务、调用 ImageGen 完成视觉生产、登记专项内审批、维护任务图与基线，以及执行返工和收尾审计。
---

# 设计生产总控台 V0.2（开源版）

使用三层架构：`P00 项目勘察对话 → 轻量总控台 → Txx 可见专项对话（可选内部子代理）`。总控台只管理任务图、状态、登记和解锁；不得读取重资料、生产设计内容或直接用内部子代理替代一级专项。

## 先选择入口

1. 先读项目内 `AGENTS.md`、`CLAUDE.md` 和现有管理文件，报告冲突，不覆盖已有内容。
2. 项目含图片、PDF、DOCX、扫描件、大量参考资料，或必须先视觉判断时，把当前用户可见对话作为 `P00｜项目勘察与基线准备`。读取 [intake-policy.md](references/intake-policy.md)，运行 `scripts/init_intake.py`，不要在同一对话创建总控台。
3. 项目仅有少量结构化文本，或已有项目负责人批准的 P00 交接包时，创建一个全新的用户可见总控台任务，再运行 `scripts/init_project.py`。不得把 P00 历史分叉或复制进总控台。
4. 读取 [state-model.md](references/state-model.md)。启动专项时再读 [delegation-policy.md](references/delegation-policy.md)；涉及图片生成或修改时再读 [visual-production-policy.md](references/visual-production-policy.md)；收尾时再读 [closure-and-retrospective.md](references/closure-and-retrospective.md)。

## 固定权限

- 只有总控台可修改 `总控台.md`、`项目基线.md`、`审批记录.md`、`状态账本.md` 和 `workflow-state.json`。
- P00 只写 `00_项目勘察/`；Txx 只写任务书授权的独占目录。共享资料只读，多执行者不得同时改同一文件。
- P00 输出基线候选，不写正式基线。Txx 输出成果和回传，不自行修改机器状态或标记完成。
- 任务书批准启动后冻结；变化写状态账本、审批记录或新一轮任务书。

## P00：隔离重资料

1. 只在 P00 读取原始图片、PDF、DOCX、截图和参考资料；必要时内部委派索引、OCR、分组核查或独立 QA。
2. 输出资料地图、项目分析、图片索引、初始基线候选、任务图建议和轻量交接包。交接包只含结论、来源路径和少量必要预览，不嵌入整批原图。
3. 项目负责人在 P00 说“确认项目分析，可以建立总控台”后，创建全新的总控台任务。新任务只接收项目路径、P00 thread_id 和交接包绝对路径。
4. 总控台登记 P00 审批并写初始基线；不得重新读取原始重资料。

## 总控操作

### 起草与启动

- “起草 Txx”：生成任务申请和任务书草案，保持 `draft`，不创建任务。
- “批准 Txx”：记录任务书批准，使任务进入 `ready`，不创建任务。
- “批准并启动 Txx”：检查依赖、任务书、写入冲突、资源预算和必需 Skill 后，使用 Codex 的“创建新任务”能力创建侧栏可见的独立项目任务。禁止用内部子代理或分叉总控台代替。
- 命名为 `任务ID｜任务名称`。注入冻结任务书绝对路径、轻量基线、读写边界、回传/成果/检查点路径、总控台 thread_id 和审批规则。
- 取得真实用户可见 thread_id 后，才置为 `in_progress`。若环境不能创建新任务，保持 `ready` 并输出完整可复制提示词；不得伪造启动成功。

### 专项执行与一次审批

- 项目负责人直接在 Txx 可见对话查看过程、上传截图、提出修改并持续返工。专项主代理可按委派策略调用内部子代理，但子代理只做后台分支。
- 涉及新建或编辑位图时，任务书必须声明 `produces_images: true` 和 `required_skills: [imagegen]`；专项主代理必须显式使用 `$imagegen`。
- 项目负责人在专项中说“Txx 成果确认，可以回传总控台”后，专项冻结版本、写确认依据与正式回传，并提示项目负责人回总控台说“同步 Txx”。
- 总控台只做一致性校验、登记审批、更新基线、完成任务和解锁下游，不重复审批同一内容。仅在版本不明、越界、冲突或影响任务图时重新询问。
- 返工优先继续原 Txx 可见对话；图片修改和截图反馈不得回流总控台。

### 收尾

- 每项批准成果执行轻量 `task-close`。
- 阶段闭环执行 `stage-close`；按收尾清单审计项目实例。若环境提供兼容的文档整理工具，可选使用，但不得让它修改本 Skill。
- 项目归档执行 `project-neat`。取消或归档不删除任务和成果。

## 确定性命令

```text
python scripts/init_intake.py <项目路径> --name <项目名> --thread-id <P00线程ID>
python scripts/init_project.py <项目路径> --name <项目名> --merge --intake-handoff 00_项目勘察/交接包.md --intake-thread-id <P00线程ID> --controller-thread-id <总控台线程ID>
python scripts/audit_workflow.py <项目路径> --strict
python scripts/render_console.py <项目路径>
python scripts/render_console.py <项目路径> --check
```

脚本只处理初始化、校验和三个自动状态表。设计判断、审批内容和基线文字仍由代理提出、项目负责人决定。
