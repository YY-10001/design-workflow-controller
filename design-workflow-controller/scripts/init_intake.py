#!/usr/bin/env python3
"""Create a non-destructive P00 intake workspace beside raw project materials."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize V0.2 P00 intake files without touching raw materials")
    parser.add_argument("target", type=Path, help="Existing or new project root")
    parser.add_argument("--name", required=True, help="Human-readable project name")
    parser.add_argument("--thread-id", required=True, help="Current user-visible P00 Codex thread ID")
    args = parser.parse_args()

    template_root = Path(__file__).resolve().parent.parent / "assets" / "intake-template"
    if not template_root.is_dir():
        print(f"ERROR: intake template not found: {template_root}", file=sys.stderr)
        return 2
    target = args.target.expanduser().resolve()
    if target.exists() and not target.is_dir():
        print(f"ERROR: target is not a directory: {target}", file=sys.stderr)
        return 2
    if not args.thread_id.strip():
        print("ERROR: --thread-id cannot be empty", file=sys.stderr)
        return 2

    intake_root = target / "00_项目勘察"
    template_files = sorted(path for path in template_root.rglob("*") if path.is_file())
    collisions = [intake_root / path.relative_to(template_root) for path in template_files]
    collisions = [path for path in collisions if path.exists()]
    if collisions:
        print("ERROR: refusing to overwrite existing P00 files:", file=sys.stderr)
        for path in collisions:
            print(f"  - {path}", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc).astimezone()
    replacements = {
        "{{PROJECT_NAME}}": args.name,
        "{{INTAKE_THREAD_ID}}": args.thread_id,
        "{{CREATED_AT}}": now.isoformat(timespec="seconds"),
    }
    rendered: list[tuple[Path, str]] = []
    try:
        for source in template_files:
            content = source.read_text(encoding="utf-8")
            for token, value in replacements.items():
                content = content.replace(token, value)
            rendered.append((intake_root / source.relative_to(template_root), content))
    except (OSError, UnicodeError) as exc:
        print(f"ERROR: could not render P00 templates: {exc}", file=sys.stderr)
        return 2

    intake_root.mkdir(parents=True, exist_ok=True)
    try:
        for destination, content in rendered:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
            temp.write_text(content, encoding="utf-8", newline="\n")
            os.replace(temp, destination)
    except OSError as exc:
        print(f"ERROR: P00 initialization stopped during write: {exc}", file=sys.stderr)
        return 2

    print(f"Initialized P00 intake workspace: {intake_root}")
    print(f"Created {len(rendered)} files; raw project materials were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
