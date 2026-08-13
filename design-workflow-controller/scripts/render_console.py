#!/usr/bin/env python3
"""Render only the three managed tables in 总控台.md from workflow-state.json."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4


STATUS_LABELS = {
    "draft": "草拟",
    "ready": "就绪",
    "in_progress": "执行中",
    "awaiting_approval": "待审批",
    "completed": "已完成",
    "paused": "暂停",
    "rework": "返工中",
    "cancelled": "已取消",
    "skipped": "已跳过",
}
SATISFIED = {"completed", "skipped"}


def cell(value: object) -> str:
    if value is None or value == "":
        return "—"
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def table_status(tasks: list[dict]) -> str:
    lines = [
        "| 任务ID | 名称 | 阶段 | 状态 | 轮次 | 优先级 | 专项任务 |",
        "|---|---|---|---|---:|---|---|",
    ]
    if not tasks:
        lines.append("| — | 尚未建立任务 | — | — | — | — | — |")
    for task in tasks:
        lines.append(
            "| {id} | {name} | {stage} | {status} | {round} | {priority} | {thread} |".format(
                id=cell(task.get("id")),
                name=cell(task.get("name")),
                stage=cell(task.get("stage")),
                status=cell(STATUS_LABELS.get(task.get("status"), task.get("status"))),
                round=cell(task.get("round")),
                priority=cell(task.get("priority")),
                thread=cell(task.get("specialist_thread_id")),
            )
        )
    return "\n".join(lines)


def table_dependencies(tasks: list[dict]) -> str:
    task_map = {task.get("id"): task for task in tasks}
    lines = [
        "| 任务ID | 依赖 | 是否满足 | 阻断项 |",
        "|---|---|---|---|",
    ]
    if not tasks:
        lines.append("| — | — | — | — |")
    for task in tasks:
        deps = task.get("dependencies", []) or []
        missing = [dep for dep in deps if dep not in task_map]
        blocked = [dep for dep in deps if dep in task_map and task_map[dep].get("status") not in SATISFIED]
        blockers = missing + blocked
        lines.append(
            f"| {cell(task.get('id'))} | {cell(', '.join(deps) if deps else '无')} | "
            f"{cell('是' if not blockers else '否')} | {cell(', '.join(blockers) if blockers else '无')} |"
        )
    return "\n".join(lines)


def table_approvals(approvals: list[dict]) -> str:
    pending = [item for item in approvals if item.get("status") == "pending"]
    lines = [
        "| 审批ID | 任务ID | 轮次 | 审批项 | 推荐/影响 |",
        "|---|---|---:|---|---|",
    ]
    if not pending:
        lines.append("| — | — | — | 当前无待登记或待审批项 | — |")
    for item in pending:
        recommendation = item.get("recommendation") or ""
        impact = item.get("impact") or ""
        combined = "；".join(part for part in (recommendation, impact) if part)
        lines.append(
            f"| {cell(item.get('id'))} | {cell(item.get('task_id'))} | {cell(item.get('round'))} | "
            f"{cell(item.get('item'))} | {cell(combined)} |"
        )
    return "\n".join(lines)


def replace_region(text: str, name: str, body: str) -> str:
    start = f"<!-- AUTO:{name}:START -->"
    end = f"<!-- AUTO:{name}:END -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    matches = pattern.findall(text)
    if len(matches) != 1:
        raise ValueError(f"expected exactly one managed region for {name}, found {len(matches)}")
    return pattern.sub(f"{start}\n{body}\n{end}", text, count=1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh managed tables in 总控台.md")
    parser.add_argument("project", type=Path, help="Project root")
    parser.add_argument("--check", action="store_true", help="Do not write; fail if the console is stale")
    args = parser.parse_args()
    root = args.project.expanduser().resolve()
    state_path = root / "workflow-state.json"
    console_path = root / "总控台.md"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        original = console_path.read_text(encoding="utf-8")
        tasks = state.get("tasks", [])
        approvals = state.get("approvals", [])
        if not isinstance(tasks, list) or not isinstance(approvals, list):
            raise ValueError("tasks and approvals must be arrays")
        updated = replace_region(original, "STATUS", table_status(tasks))
        updated = replace_region(updated, "DEPENDENCIES", table_dependencies(tasks))
        updated = replace_region(updated, "APPROVALS", table_approvals(approvals))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if updated == original:
        print("Console is current; no changes needed.")
        return 0
    if args.check:
        print("Console is stale; run without --check to refresh it.")
        return 1

    temp = console_path.with_name(f".{console_path.name}.{uuid4().hex}.tmp")
    try:
        temp.write_text(updated, encoding="utf-8", newline="\n")
        os.replace(temp, console_path)
    except OSError as exc:
        print(f"ERROR: could not update console: {exc}", file=sys.stderr)
        return 2
    print("Updated only the STATUS, DEPENDENCIES, and APPROVALS regions in 总控台.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
