#!/usr/bin/env python3
"""
register_agents.py

Scans agents/**/manifest.json and builds the consolidated live Capability
Registry the Orchestrator's task_router.py reads at startup.

Usage:
    python scripts/register_agents.py                 # print registry to stdout
    python scripts/register_agents.py --out registry.json   # write to file
    python scripts/register_agents.py --check          # exit 1 if any manifest is missing/unreadable

This does not modify config/agents.yaml (that file is just a module-path index).
It only reads manifest.json files — each agent's manifest is the source of truth.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_GLOB = [
    str(REPO_ROOT / "agents" / "**" / "manifest.json"),
    str(REPO_ROOT / "core" / "**" / "manifest.json"),
    str(REPO_ROOT / "clients" / "**" / "manifest.json"),
]  # core/ holds a few platform agents (e.g. API Contract AI); clients/ holds
   # client-owned named instances (e.g. Jain) configured on top of platform engines


def load_registry():
    registry = {}
    errors = []
    all_paths = sorted(p for pattern in AGENTS_GLOB for p in glob.glob(pattern, recursive=True))
    for path in all_paths:
        try:
            with open(path) as f:
                manifest = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            errors.append(f"{path}: {e}")
            continue

        agent_id = manifest.get("id")
        if not agent_id:
            errors.append(f"{path}: missing required field 'id'")
            continue

        if agent_id in registry:
            errors.append(
                f"{path}: duplicate agent id '{agent_id}' "
                f"(already registered from {registry[agent_id]['_source']})"
            )
            continue

        manifest["_source"] = str(Path(path).relative_to(REPO_ROOT))
        registry[agent_id] = manifest

    return registry, errors


def main():
    parser = argparse.ArgumentParser(description="Build the agent Capability Registry from manifest.json files")
    parser.add_argument("--out", help="Write registry JSON to this file instead of stdout")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if any manifest failed to load")
    args = parser.parse_args()

    registry, errors = load_registry()

    if errors:
        print(f"⚠  {len(errors)} issue(s) found while building the registry:", file=sys.stderr)
        for e in errors:
            print(f"   - {e}", file=sys.stderr)

    output = json.dumps(registry, indent=2)
    if args.out:
        Path(args.out).write_text(output)
        print(f"Registry written to {args.out} ({len(registry)} agents)")
    else:
        print(output)
        print(f"\n{len(registry)} agents registered.", file=sys.stderr)

    if args.check and errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
