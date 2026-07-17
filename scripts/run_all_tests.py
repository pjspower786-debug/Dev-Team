#!/usr/bin/env python3
"""
run_all_tests.py

Discovers every agents/**/tests/ folder and runs pytest across all of them in
one pass, plus the top-level tests/ (platform-level tests, not agent-specific).

Usage:
    python scripts/run_all_tests.py                  # run everything
    python scripts/run_all_tests.py --agent backend-ai  # run just one agent's tests
                                                          (matched against manifest.json id)
    python scripts/run_all_tests.py --list            # list discovered test dirs, don't run

Requires pytest (see requirements.txt). Exits with pytest's own exit code so it's
safe to use as a CI gate.
"""
import argparse
import glob
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def discover_test_dirs():
    """Return list of (agent_id_or_None, test_dir_path)."""
    dirs = []

    manifest_globs = [
        str(REPO_ROOT / "agents" / "**" / "manifest.json"),
        str(REPO_ROOT / "core" / "**" / "manifest.json"),
        str(REPO_ROOT / "clients" / "**" / "manifest.json"),
    ]
    manifest_paths = sorted(p for pattern in manifest_globs for p in glob.glob(pattern, recursive=True))
    for manifest_path in manifest_paths:
        agent_dir = Path(manifest_path).parent
        test_dir = agent_dir / "tests"
        if test_dir.is_dir():
            try:
                agent_id = json.loads(Path(manifest_path).read_text()).get("id")
            except json.JSONDecodeError:
                agent_id = None
            dirs.append((agent_id, test_dir))

    top_level_tests = REPO_ROOT / "tests"
    if top_level_tests.is_dir():
        dirs.append((None, top_level_tests))

    # Some things (the Orchestrator itself under core/, the Admin UI under
    # admin/) are platform infrastructure, not a registered agent — they have
    # no manifest.json but still deserve test discovery.
    seen = {str(path) for _, path in dirs}
    for base_dir in ["core", "admin"]:
        for tests_dir in sorted((REPO_ROOT / base_dir).glob("**/tests")):
            if tests_dir.is_dir() and str(tests_dir) not in seen:
                dirs.append((None, tests_dir))
                seen.add(str(tests_dir))

    return dirs


def main():
    parser = argparse.ArgumentParser(description="Run tests across all agents (and platform-level tests)")
    parser.add_argument("--agent", help="Only run this agent's tests (matched by manifest.json id)")
    parser.add_argument("--list", action="store_true", help="List discovered test directories and exit")
    args = parser.parse_args()

    test_dirs = discover_test_dirs()

    if args.agent:
        test_dirs = [(aid, path) for aid, path in test_dirs if aid == args.agent]
        if not test_dirs:
            print(f"No test directory found for agent id '{args.agent}'.", file=sys.stderr)
            sys.exit(1)

    if args.list:
        for agent_id, path in test_dirs:
            label = agent_id or "(platform-level)"
            print(f"{label:30s} {path.relative_to(REPO_ROOT)}")
        return

    if not test_dirs:
        print("No test directories discovered.", file=sys.stderr)
        sys.exit(1)

    paths = [str(p) for _, p in test_dirs]
    print(f"Running pytest across {len(paths)} test director{'y' if len(paths) == 1 else 'ies'}...\n")

    result = subprocess.run([sys.executable, "-m", "pytest", *paths, "-v"], cwd=REPO_ROOT)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
