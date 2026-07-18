#!/usr/bin/env python3
"""
bootstrap_project.py

CLI wrapper around core/dashboard/project_manager.py — the same logic the
Admin UI's Projects tab uses, so the CLI and the UI can never drift apart.

Usage:
    python scripts/bootstrap_project.py new_hospital --type hmis
    python scripts/bootstrap_project.py new_custom_project --type _base
    python scripts/bootstrap_project.py --list-types
"""
import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from core.dashboard.project_manager import create_project, available_templates, ProjectError


def main():
    parser = argparse.ArgumentParser(description="Scaffold a new project from a template")
    parser.add_argument("project_name", nargs="?", help="New project folder name (e.g. new_hospital)")
    parser.add_argument("--type", default="_base", help="Template to copy from templates/project/ (default: _base)")
    parser.add_argument("--list-types", action="store_true", help="List available templates and exit")
    args = parser.parse_args()

    if args.list_types or not args.project_name:
        print("Available templates:")
        for t in available_templates(REPO_ROOT):
            print(f"  - {t}")
        sys.exit(0 if args.list_types else 1)

    try:
        create_project(REPO_ROOT, args.project_name, template_type=args.type)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    print(f"✓ Created projects/{args.project_name} from templates/project/{args.type}")
    print(f"  Next: review projects/{args.project_name}/config.json and adjust project-specific settings.")


if __name__ == "__main__":
    main()
