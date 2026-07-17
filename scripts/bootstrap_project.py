#!/usr/bin/env python3
"""
bootstrap_project.py

Scaffolds a new customer project by copying a template from templates/project/
into projects/<name>/, then fills in the copied config.json with the real
project name — instead of the Orchestrator (or a human) generating structure
from scratch every time.

Usage:
    python scripts/bootstrap_project.py new_hospital --type hmis
    python scripts/bootstrap_project.py new_custom_project --type _base
    python scripts/bootstrap_project.py --list-types

If --type is omitted, defaults to _base (the generic template).
Refuses to overwrite an existing projects/<name>/ directory.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates" / "project"
PROJECTS_DIR = REPO_ROOT / "projects"


def available_types():
    if not TEMPLATES_DIR.is_dir():
        return []
    return sorted(p.name for p in TEMPLATES_DIR.iterdir() if p.is_dir())


def main():
    parser = argparse.ArgumentParser(description="Scaffold a new project from a template")
    parser.add_argument("project_name", nargs="?", help="New project folder name (e.g. new_hospital)")
    parser.add_argument("--type", default="_base", help="Template to copy from templates/project/ (default: _base)")
    parser.add_argument("--list-types", action="store_true", help="List available templates and exit")
    args = parser.parse_args()

    if args.list_types or not args.project_name:
        types = available_types()
        print("Available templates:")
        for t in types:
            print(f"  - {t}")
        if not args.project_name:
            sys.exit(0 if args.list_types else 1)

    template_path = TEMPLATES_DIR / args.type
    if not template_path.is_dir():
        print(f"Template '{args.type}' not found under {TEMPLATES_DIR}.", file=sys.stderr)
        print(f"Available: {', '.join(available_types())}", file=sys.stderr)
        sys.exit(1)

    dest_path = PROJECTS_DIR / args.project_name
    if dest_path.exists():
        print(f"projects/{args.project_name} already exists — refusing to overwrite.", file=sys.stderr)
        sys.exit(1)

    shutil.copytree(template_path, dest_path)

    config_path = dest_path / "config.json"
    if config_path.is_file():
        config = json.loads(config_path.read_text())
        config["project_name"] = args.project_name
        config["created_from_template"] = f"templates/project/{args.type}"
        config_path.write_text(json.dumps(config, indent=2))

    print(f"✓ Created projects/{args.project_name} from templates/project/{args.type}")
    print(f"  Next: review projects/{args.project_name}/config.json and adjust project-specific settings.")


if __name__ == "__main__":
    main()
