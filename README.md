# design-workflow-controller

一个面向复杂设计生产项目的 Codex Skill。它以“P00 项目勘察 → 轻量总控台 → Txx 可见专项任务”的结构，管理项目勘察、任务依赖、人工审批、状态登记、视觉生产和收尾审计。

## 适用场景

- 建筑方案与概念文本生产
- 分析图、效果图与演示文稿协作
- 大量图片、PDF、DOCX 或参考资料的隔离勘察
- 多阶段专项任务、依赖解锁与人工审批
- 项目基线、状态账本和成果回传管理

## 安装

将 `design-workflow-controller` 文件夹复制到你的 Codex Skills 目录。Windows 的默认位置通常是：

```text
%USERPROFILE%\.codex\skills\design-workflow-controller
```

安装后重启 Codex，或重新加载 Skills。

## 使用

当任务涉及复杂设计生产、项目勘察、多阶段专项或审批依赖时，直接描述你的项目目标和现有资料。Skill 会根据资料量和任务结构，选择 P00 勘察入口或轻量总控台入口。

Skill 自带以下非破坏性脚本：

- `init_intake.py`：初始化 P00 项目勘察区
- `init_project.py`：初始化设计生产总控台
- `audit_workflow.py`：审计工作流状态
- `render_console.py`：刷新或检查总控台状态表

脚本只处理初始化、校验和自动状态表；设计判断、审批内容与项目基线仍由用户和代理共同决定。

## 安全边界

- 不覆盖已有项目内容
- 不把原始重资料复制进总控台
- 不用内部子代理替代用户可见的一级专项任务
- 不在未经批准的情况下启动、完成或解锁任务

## 许可证

[MIT License](LICENSE)
