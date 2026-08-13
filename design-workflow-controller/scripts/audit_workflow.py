#!/usr/bin/env python3
"""Audit deterministic integrity rules for workflow-state.json."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "draft",
    "ready",
    "in_progress",
    "awaiting_approval",
    "completed",
    "paused",
    "rework",
    "cancelled",
    "skipped",
}
ACTIVE_STATUSES = {"in_progress", "rework"}
STARTED_STATUSES = {"in_progress", "awaiting_approval", "completed", "rework"}
SATISFIED_DEPENDENCIES = {"completed", "skipped"}
VALID_APPROVAL_STATUSES = {"pending", "approved", "rejected", "superseded", "cancelled"}
VALID_SCHEMA_VERSIONS = {"0.1", "0.2"}
THREAD_ID_PATTERN = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class DuplicateKeyError(ValueError):
    pass


def no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def duplicates(values: list[Any]) -> list[Any]:
    return sorted(value for value, count in Counter(values).items() if value is not None and count > 1)


def is_inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def resolved_project_path(root: Path, value: Any) -> tuple[Path | None, str | None]:
    if value in (None, ""):
        return None, None
    if not isinstance(value, str):
        return None, "path is not a string"
    raw = Path(value)
    if raw.is_absolute():
        return None, "path must be relative to project root"
    resolved = (root / raw).resolve()
    if not is_inside(root, resolved):
        return None, "path escapes project root"
    return resolved, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit workflow-state.json")
    parser.add_argument("project", type=Path, help="Project root")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failure")
    args = parser.parse_args()
    root = args.project.expanduser().resolve()
    state_path = root / "workflow-state.json"
    errors: list[str] = []
    warnings: list[str] = []

    try:
        state = json.loads(state_path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys)
    except FileNotFoundError:
        print(f"ERROR: missing {state_path}", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, UnicodeError, DuplicateKeyError) as exc:
        print(f"ERROR: invalid workflow-state.json: {exc}", file=sys.stderr)
        return 2

    required_top = {
        "schema_version",
        "project",
        "tasks",
        "approvals",
        "returns",
        "deliverables",
        "baseline_entries",
        "status_ledger",
        "closure",
    }
    for key in sorted(required_top - set(state)):
        errors.append(f"missing top-level field: {key}")
    schema_version = state.get("schema_version")
    if schema_version not in VALID_SCHEMA_VERSIONS:
        errors.append("schema_version must be '0.1' or '0.2'")
    is_v02 = schema_version == "0.2"

    project = state.get("project")
    if not isinstance(project, dict):
        errors.append("project must be an object")
        project = {}
    if is_v02:
        controller_thread_id = project.get("controller_thread_id")
        if controller_thread_id is not None and not THREAD_ID_PATTERN.fullmatch(str(controller_thread_id)):
            errors.append("V0.2 controller_thread_id must be a real user-visible thread UUID or null")
        intake = project.get("intake")
        if not isinstance(intake, dict):
            errors.append("V0.2 project.intake must be an object")
            intake = {}
        intake_mode = intake.get("mode")
        intake_status = intake.get("status")
        if intake_mode not in {"required", "skipped"}:
            errors.append("V0.2 project.intake.mode must be required or skipped")
        if intake_status not in {"approved", "skipped"}:
            errors.append("V0.2 project.intake.status must be approved or skipped")
        if intake_mode == "required":
            if intake_status != "approved":
                errors.append("required P00 intake must be approved before controller initialization")
            if not THREAD_ID_PATTERN.fullmatch(str(intake.get("thread_id") or "")):
                errors.append("required P00 intake has invalid user-visible thread_id")
            handoff_path, handoff_issue = resolved_project_path(root, intake.get("handoff_path"))
            if handoff_issue or handoff_path is None or not handoff_path.is_file():
                errors.append("required P00 intake has invalid handoff_path")
        elif any(intake.get(key) is not None for key in ("thread_id", "handoff_path", "approval_id")):
            warnings.append("skipped P00 intake should not carry thread, handoff, or approval references")

    collections: dict[str, list[dict[str, Any]]] = {}
    for key in ("tasks", "approvals", "returns", "deliverables", "baseline_entries", "status_ledger"):
        value = state.get(key, [])
        if not isinstance(value, list):
            errors.append(f"{key} must be an array")
            value = []
        collections[key] = [item for item in value if isinstance(item, dict)]
        if len(collections[key]) != len(value):
            errors.append(f"{key} contains non-object items")

    tasks = collections["tasks"]
    approvals = collections["approvals"]
    returns = collections["returns"]
    deliverables = collections["deliverables"]
    baselines = collections["baseline_entries"]
    ledger = collections["status_ledger"]

    for label, items in (
        ("task", tasks),
        ("approval", approvals),
        ("return", returns),
        ("deliverable", deliverables),
        ("baseline", baselines),
    ):
        dupes = duplicates([item.get("id") for item in items])
        if dupes:
            errors.append(f"duplicate {label} IDs: {', '.join(map(str, dupes))}")

    task_map = {item.get("id"): item for item in tasks if item.get("id")}
    approval_map = {item.get("id"): item for item in approvals if item.get("id")}
    deliverable_map = {item.get("id"): item for item in deliverables if item.get("id")}
    if is_v02:
        intake = project.get("intake") or {}
        intake_approval_id = intake.get("approval_id")
        if intake_approval_id:
            intake_approval = approval_map.get(intake_approval_id)
            if not intake_approval or intake_approval.get("subject_type") != "intake" or intake_approval.get("status") != "approved":
                errors.append("project.intake.approval_id does not reference an approved intake approval")

    for task in tasks:
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id.strip():
            errors.append("task has missing or invalid id")
            continue
        if not isinstance(task.get("name"), str) or not task.get("name", "").strip():
            errors.append(f"{task_id}: missing name")
        status = task.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"{task_id}: invalid status {status!r}")
        if is_v02:
            if task.get("execution_mode") != "visible_thread":
                errors.append(f"{task_id}: V0.2 primary task execution_mode must be visible_thread")
            if task.get("specialist_thread_kind") != "user_visible":
                errors.append(f"{task_id}: V0.2 primary task specialist_thread_kind must be user_visible")
            if task.get("review_location") != "specialist_thread":
                errors.append(f"{task_id}: V0.2 review_location must be specialist_thread")
            if not isinstance(task.get("produces_images"), bool):
                errors.append(f"{task_id}: V0.2 produces_images must be boolean")
            required_skills = task.get("required_skills")
            if not isinstance(required_skills, list) or not all(isinstance(value, str) for value in required_skills):
                errors.append(f"{task_id}: V0.2 required_skills must be an array of strings")
                required_skills = []
            if task.get("produces_images") is True and "imagegen" not in required_skills:
                errors.append(f"{task_id}: image-producing task must require imagegen")
        round_value = task.get("round")
        if not isinstance(round_value, int) or round_value < 1:
            errors.append(f"{task_id}: round must be a positive integer")
        deps = task.get("dependencies", [])
        if not isinstance(deps, list):
            errors.append(f"{task_id}: dependencies must be an array")
            deps = []
        if task_id in deps:
            errors.append(f"{task_id}: task cannot depend on itself")
        for dep in deps:
            if dep not in task_map:
                errors.append(f"{task_id}: missing dependency {dep}")
        if status in STARTED_STATUSES:
            blocked = [dep for dep in deps if dep in task_map and task_map[dep].get("status") not in SATISFIED_DEPENDENCIES]
            if blocked:
                errors.append(f"{task_id}: started before dependencies were satisfied: {', '.join(blocked)}")
        for field in ("split_from",):
            related = task.get(field)
            if related and related not in task_map:
                errors.append(f"{task_id}: {field} references missing task {related}")
        for field in ("replaces", "merged_from"):
            related_values = task.get(field, []) or []
            if not isinstance(related_values, list):
                errors.append(f"{task_id}: {field} must be an array")
                continue
            for related in related_values:
                if related not in task_map:
                    errors.append(f"{task_id}: {field} references missing task {related}")
        for approval_id in task.get("approval_ids", []) or []:
            if approval_id not in approval_map:
                errors.append(f"{task_id}: references missing approval {approval_id}")
        for deliverable_id in task.get("deliverable_ids", []) or []:
            if deliverable_id not in deliverable_map:
                errors.append(f"{task_id}: references missing deliverable {deliverable_id}")
        if status in {"ready", "in_progress", "awaiting_approval", "rework", "completed"}:
            path, issue = resolved_project_path(root, task.get("task_brief_path"))
            if issue or path is None or not path.is_file():
                errors.append(f"{task_id}: active/approved task has invalid task_brief_path")
        if status in {"awaiting_approval", "completed"}:
            path, issue = resolved_project_path(root, task.get("return_path"))
            if issue or path is None or not path.is_file():
                errors.append(f"{task_id}: awaiting/completed task has invalid return_path")
        if status == "completed":
            approved = [aid for aid in task.get("approval_ids", []) or [] if approval_map.get(aid, {}).get("status") == "approved"]
            if not approved:
                errors.append(f"{task_id}: completed without an approved approval")
            if is_v02:
                specialist_approved = [
                    aid
                    for aid in approved
                    if approval_map.get(aid, {}).get("origin") == "specialist_thread"
                    and approval_map.get(aid, {}).get("source_thread_id") == task.get("specialist_thread_id")
                ]
                if not specialist_approved:
                    errors.append(f"{task_id}: V0.2 completed task lacks approval evidence from its visible specialist thread")
        if status in {"in_progress", "awaiting_approval", "rework"} and not task.get("specialist_thread_id"):
            warnings.append(f"{task_id}: active task has no specialist_thread_id; confirm prompt/manual fallback")
        if is_v02 and status in {"in_progress", "awaiting_approval", "rework", "completed"}:
            if not THREAD_ID_PATTERN.fullmatch(str(task.get("specialist_thread_id") or "")):
                errors.append(f"{task_id}: active/completed V0.2 task must use a real user-visible thread UUID")

    graph = {task_id: [dep for dep in task.get("dependencies", []) if dep in task_map] for task_id, task in task_map.items()}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str, chain: list[str]) -> None:
        if node in visiting:
            errors.append(f"dependency cycle: {' -> '.join(chain + [node])}")
            return
        if node in visited:
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            visit(dep, chain + [node])
        visiting.remove(node)
        visited.add(node)

    for task_id in graph:
        visit(task_id, [])

    for approval in approvals:
        approval_id = approval.get("id", "<missing>")
        if approval.get("status") not in VALID_APPROVAL_STATUSES:
            errors.append(f"{approval_id}: invalid approval status")
        subject_type = approval.get("subject_type", "task" if not is_v02 else None)
        if subject_type == "task":
            if approval.get("task_id") not in task_map:
                errors.append(f"{approval_id}: references missing task {approval.get('task_id')}")
        elif subject_type == "intake" and is_v02:
            if approval.get("task_id") is not None:
                errors.append(f"{approval_id}: intake approval task_id must be null")
        else:
            errors.append(f"{approval_id}: invalid approval subject_type {subject_type!r}")
        if approval.get("status") == "approved" and not approval.get("decided_at"):
            errors.append(f"{approval_id}: approved without decided_at")
        if is_v02 and approval.get("status") == "approved":
            origin = approval.get("origin")
            if origin not in {"controller", "specialist_thread"}:
                errors.append(f"{approval_id}: approved V0.2 approval has invalid origin")
            if origin == "specialist_thread" and not THREAD_ID_PATTERN.fullmatch(str(approval.get("source_thread_id") or "")):
                errors.append(f"{approval_id}: specialist approval lacks a valid source_thread_id")
            if origin == "specialist_thread":
                evidence_path, evidence_issue = resolved_project_path(root, approval.get("evidence_path"))
                if evidence_issue or evidence_path is None or not evidence_path.is_file():
                    errors.append(f"{approval_id}: specialist approval has invalid evidence_path")
                if subject_type == "task":
                    task = task_map.get(approval.get("task_id"))
                    if task and approval.get("source_thread_id") != task.get("specialist_thread_id"):
                        errors.append(f"{approval_id}: specialist approval source thread does not match the task thread")

    accepted_by_round: dict[tuple[Any, Any], list[str]] = defaultdict(list)
    for item in returns:
        return_id = item.get("id", "<missing>")
        task_id = item.get("task_id")
        if task_id not in task_map:
            errors.append(f"{return_id}: references missing task {task_id}")
        if item.get("status") == "accepted":
            accepted_by_round[(task_id, item.get("round"))].append(str(return_id))
        path, issue = resolved_project_path(root, item.get("path"))
        if issue:
            errors.append(f"{return_id}: {issue}")
        elif item.get("status") == "accepted" and (path is None or not path.is_file()):
            errors.append(f"{return_id}: accepted return path does not exist")
    for key, ids in accepted_by_round.items():
        if len(ids) > 1:
            errors.append(f"{key[0]} round {key[1]} has multiple accepted returns: {', '.join(ids)}")

    for item in deliverables:
        deliverable_id = item.get("id", "<missing>")
        if item.get("task_id") not in task_map:
            errors.append(f"{deliverable_id}: references missing task {item.get('task_id')}")
        formal = item.get("status") in {"approved", "completed"}
        if formal and not item.get("version"):
            errors.append(f"{deliverable_id}: formal deliverable has no version")
        approval = approval_map.get(item.get("approval_id"))
        if formal and (not approval or approval.get("status") != "approved"):
            errors.append(f"{deliverable_id}: formal deliverable lacks a valid approved approval")
        path, issue = resolved_project_path(root, item.get("path"))
        if issue:
            errors.append(f"{deliverable_id}: {issue}")
        elif formal and (path is None or not path.exists()):
            errors.append(f"{deliverable_id}: formal deliverable path does not exist")

    for item in baselines:
        baseline_id = item.get("id", "<missing>")
        approval = approval_map.get(item.get("approval_id"))
        if not approval or approval.get("status") != "approved":
            errors.append(f"{baseline_id}: baseline entry lacks a valid approved approval")
        source_kind = item.get("source_kind", "task" if not is_v02 else None)
        if source_kind == "task":
            if item.get("source_task_id") not in task_map:
                errors.append(f"{baseline_id}: references missing source task")
            if approval and approval.get("subject_type", "task") != "task":
                errors.append(f"{baseline_id}: task baseline entry uses non-task approval")
        elif source_kind == "intake" and is_v02:
            if item.get("source_task_id") is not None:
                errors.append(f"{baseline_id}: intake baseline source_task_id must be null")
            if approval and approval.get("subject_type") != "intake":
                errors.append(f"{baseline_id}: intake baseline entry uses non-intake approval")
        else:
            errors.append(f"{baseline_id}: invalid source_kind {source_kind!r}")
        if not item.get("version"):
            errors.append(f"{baseline_id}: missing baseline version")
        path, issue = resolved_project_path(root, item.get("path"))
        if issue:
            errors.append(f"{baseline_id}: {issue}")
        elif path is not None and not path.exists():
            errors.append(f"{baseline_id}: baseline path does not exist")

    latest_status: dict[str, Any] = {}
    for item in ledger:
        task_id = item.get("task_id")
        if task_id not in task_map:
            errors.append(f"status ledger references missing task {task_id}")
        else:
            latest_status[task_id] = item.get("to")
    for task_id, task in task_map.items():
        if task_id in latest_status and latest_status[task_id] != task.get("status"):
            errors.append(f"{task_id}: status drift (task={task.get('status')}, ledger={latest_status[task_id]})")
        elif task.get("status") != "draft" and task_id not in latest_status:
            errors.append(f"{task_id}: non-draft task has no status ledger entry")
        elif task.get("status") == "draft" and task_id not in latest_status:
            warnings.append(f"{task_id}: draft task has no initial status ledger entry")

    active_scopes: list[tuple[str, Path]] = []
    for task_id, task in task_map.items():
        if task.get("status") not in ACTIVE_STATUSES:
            continue
        contract = task.get("write_contract") or {}
        for value in contract.get("exclusive_dirs", []) or []:
            path, issue = resolved_project_path(root, value)
            if issue or path is None:
                errors.append(f"{task_id}: invalid exclusive write directory {value!r}")
            else:
                active_scopes.append((task_id, path))
    for index, (left_id, left_path) in enumerate(active_scopes):
        for right_id, right_path in active_scopes[index + 1 :]:
            if left_id == right_id:
                continue
            if is_inside(left_path, right_path) or is_inside(right_path, left_path):
                errors.append(f"write conflict: {left_id} and {right_id} have overlapping exclusive directories")

    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")
    print(f"Audit summary: {len(errors)} error(s), {len(warnings)} warning(s)")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
