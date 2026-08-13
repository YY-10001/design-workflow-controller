#!/usr/bin/env python3
"""Initialize a non-destructive V0.2 design workflow controller instance."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create V0.2 controller files without overwriting existing content."
    )
    parser.add_argument("target", type=Path, help="Project directory to initialize")
    parser.add_argument("--name", required=True, help="Human-readable project name")
    parser.add_argument("--owner", default="项目负责人", help="Project decision owner (default: 项目负责人)")
    parser.add_argument("--project-id", help="Stable project ID; generated when omitted")
    parser.add_argument("--controller-thread-id", help="User-visible controller Codex thread ID")
    parser.add_argument("--intake-thread-id", help="Approved user-visible P00 thread ID")
    parser.add_argument(
        "--intake-handoff",
        type=Path,
        help="Approved P00 handoff path, absolute inside the project or relative to project root",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        help="Allow a non-empty project directory, while still refusing all file collisions",
    )
    return parser.parse_args()


def safe_project_id(value: str | None, now: datetime) -> str:
    project_id = value or f"P-{now:%Y%m%d}-{uuid4().hex[:8]}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,63}", project_id):
        raise ValueError("project ID must be 3-64 characters: letters, digits, dot, underscore, hyphen")
    return project_id


def project_relative_path(root: Path, value: Path) -> str:
    candidate = value.expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("intake handoff must stay inside the project root") from exc
    if not resolved.is_file():
        raise ValueError(f"intake handoff does not exist: {resolved}")
    return relative.as_posix()


def main() -> int:
    args = parse_args()
    template_root = Path(__file__).resolve().parent.parent / "assets" / "project-template"
    if not template_root.is_dir():
        print(f"ERROR: project template not found: {template_root}", file=sys.stderr)
        return 2

    target = args.target.expanduser().resolve()
    if target.exists() and not target.is_dir():
        print(f"ERROR: target is not a directory: {target}", file=sys.stderr)
        return 2

    existing_items = list(target.iterdir()) if target.exists() else []
    if existing_items and not args.merge:
        print("ERROR: target is non-empty; inspect it first, then rerun with --merge", file=sys.stderr)
        return 2

    template_files = sorted(path for path in template_root.rglob("*") if path.is_file())
    collisions = [target / path.relative_to(template_root) for path in template_files]
    collisions = [path for path in collisions if path.exists()]
    if collisions:
        print("ERROR: refusing to overwrite existing controller files:", file=sys.stderr)
        for path in collisions:
            print(f"  - {path}", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc).astimezone()
    try:
        project_id = safe_project_id(args.project_id, now)
        if bool(args.intake_handoff) != bool(args.intake_thread_id):
            raise ValueError("--intake-handoff and --intake-thread-id must be provided together")
        intake_handoff = project_relative_path(target, args.intake_handoff) if args.intake_handoff else None
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


    intake_mode = "required" if intake_handoff else "skipped"
    intake_status = "approved" if intake_handoff else "skipped"
    replacements = {
        "{{PROJECT_ID}}": project_id,
        "{{PROJECT_NAME}}": args.name,
        "{{OWNER}}": args.owner,
        "{{CREATED_AT}}": now.isoformat(timespec="seconds"),
        "{{CREATED_DATE}}": now.date().isoformat(),
        "{{CONTROLLER_THREAD_ID_JSON}}": json.dumps(args.controller_thread_id, ensure_ascii=False),
        "{{INTAKE_MODE}}": intake_mode,
        "{{INTAKE_STATUS}}": intake_status,
        "{{INTAKE_THREAD_ID_JSON}}": json.dumps(args.intake_thread_id, ensure_ascii=False),
        "{{INTAKE_HANDOFF_PATH_JSON}}": json.dumps(intake_handoff, ensure_ascii=False),
    }

    rendered: list[tuple[Path, str]] = []
    try:
        for source in template_files:
            content = source.read_text(encoding="utf-8")
            for token, value in replacements.items():
                content = content.replace(token, value)
            if source.suffix.lower() == ".json":
                json.loads(content)
            rendered.append((target / source.relative_to(template_root), content))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: could not render templates: {exc}", file=sys.stderr)
        return 2

    target.mkdir(parents=True, exist_ok=True)
    for directory in ("tasks", "deliverables", "retrospectives", "checkpoints"):
        (target / directory).mkdir(exist_ok=True)
    try:
        for destination, content in rendered:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
            temp.write_text(content, encoding="utf-8", newline="\n")
            os.replace(temp, destination)
    except OSError as exc:
        print(f"ERROR: initialization stopped during write: {exc}", file=sys.stderr)
        return 2


    print(f"Initialized design workflow controller V0.2: {target}")
    print(f"Project ID: {project_id}")
    print(f"Created {len(rendered)} files; existing files were not overwritten.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
