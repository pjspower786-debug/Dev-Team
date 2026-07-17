#!/usr/bin/env python3
"""
validate_manifests.py

Validates every agents/**/manifest.json against the manifest contract:
  - required fields present: id, name, version, role, model, tools, permissions, dependencies
  - id is unique across the whole repo
  - id follows kebab-case (e.g. "backend-ai")
  - every entry in `dependencies` refers to an id that actually exists somewhere
    in the registry (catches typos/renamed agents before the Orchestrator hits them at runtime)

Usage:
    python scripts/validate_manifests.py          # human-readable report
    python scripts/validate_manifests.py --ci      # quiet, exit code only (for CI/pre-commit)

Exit code 0 = all manifests valid. Exit code 1 = at least one problem found.
"""
import argparse
import glob
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_GLOB = [
    str(REPO_ROOT / "agents" / "**" / "manifest.json"),
    str(REPO_ROOT / "core" / "**" / "manifest.json"),
    str(REPO_ROOT / "clients" / "**" / "manifest.json"),
]

REQUIRED_FIELDS = ["id", "name", "version", "role", "model", "tools", "permissions", "dependencies"]
KEBAB_CASE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def validate_all():
    manifests = {}
    problems = []

    paths = sorted(p for pattern in AGENTS_GLOB for p in glob.glob(pattern, recursive=True))
    if not paths:
        return manifests, [f"No manifest.json files found under {AGENTS_GLOB}"]

    # Pass 1: load + structural checks
    for path in paths:
        rel = str(Path(path).relative_to(REPO_ROOT))
        try:
            with open(path) as f:
                m = json.load(f)
        except json.JSONDecodeError as e:
            problems.append(f"{rel}: invalid JSON — {e}")
            continue

        missing = [f for f in REQUIRED_FIELDS if f not in m]
        if missing:
            problems.append(f"{rel}: missing field(s): {', '.join(missing)}")
            continue

        if not KEBAB_CASE.match(m["id"]):
            problems.append(f"{rel}: id '{m['id']}' is not kebab-case")

        if m["id"] in manifests:
            problems.append(f"{rel}: duplicate id '{m['id']}' (also used by {manifests[m['id']]['_source']})")
            continue

        m["_source"] = rel
        manifests[m["id"]] = m

    # Pass 2: dependency integrity (needs the full id set first)
    known_ids = set(manifests.keys())
    for agent_id, m in manifests.items():
        for dep in m.get("dependencies", []):
            if dep not in known_ids:
                problems.append(
                    f"{m['_source']}: depends on '{dep}', which doesn't match any registered agent id "
                    f"(typo, or that agent's manifest.json id doesn't match)"
                )

    return manifests, problems


def main():
    parser = argparse.ArgumentParser(description="Validate all agent manifest.json files")
    parser.add_argument("--ci", action="store_true", help="Quiet mode — only print problems, no summary noise")
    args = parser.parse_args()

    manifests, problems = validate_all()

    if not args.ci:
        print(f"Checked {len(manifests)} manifest(s) under agents/\n")

    if problems:
        print(f"✗ {len(problems)} problem(s) found:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)

    print("✓ All manifests valid.")
    sys.exit(0)


if __name__ == "__main__":
    main()
