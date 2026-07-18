#!/usr/bin/env python3
"""
demo.py

Walks through the full pipeline for real, step by step, printing what's
happening and what got generated at each stage — the thing to run if you want
to *watch* this work rather than just see green test output.

Usage:
    python scripts/demo.py
        Uses your real CLAUDE_API_KEY (from .env) to actually generate code.
        Uses local git only — no PR is opened unless GITHUB_TOKEN is set
        and --open-pr is passed, since opening a real PR needs a real repo
        to open it against.

    python scripts/demo.py --fake
        Uses a FakeProvider/FakePRClient instead of real Claude/GitHub — no
        API key needed. This is how the whole script's control flow was
        verified before you ever ran it, and it's a fast way to see the
        shape of the pipeline without spending API credits.

    python scripts/demo.py --open-pr
        Also attempts a real PR via GitHubPRClient. Needs GITHUB_TOKEN and a
        real GitHub repo — set GITHUB_REPO=owner/repo in .env first.

Runs against projects/demo/ so it never touches your real HMIS/School ERP/
Hotel PMS/Vendor Hub project state.
"""
import argparse
import sys
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from dotenv import load_dotenv
load_dotenv(REPO_ROOT / ".env")

from core.orchestrator.orchestrator import Orchestrator
from core.api_contract.api_contract import APIContract
from agents.backend.backend_ai import BackendAI
from agents.frontend.frontend_ai import FrontendAI
from agents.git.git_ai.git_ai import GitAI

PROJECT = "demo"


class FakeProvider:
    def __init__(self, response):
        self.response = response

    def generate(self, prompt, system=None, max_tokens=4096):
        return self.response


class FakePRClient:
    def create_pr(self, branch, base, title, body, repo=None):
        return {"number": 0, "url": "(fake — no real PR opened, use --open-pr with real GITHUB_TOKEN)"}


def step(n, total, label):
    print(f"\n[{n}/{total}] {label}")
    print("-" * 60)


def main():
    parser = argparse.ArgumentParser(description="Run the full Dev Team pipeline end to end, for real.")
    parser.add_argument("--fake", action="store_true", help="Use fake provider/PR client — no API key needed")
    parser.add_argument("--open-pr", action="store_true", help="Also attempt a real GitHub PR (needs GITHUB_TOKEN + GITHUB_REPO)")
    args = parser.parse_args()

    total_steps = 5
    orch = Orchestrator(REPO_ROOT)

    # --- Step 1: define and approve the API contract ---
    step(1, total_steps, "API Contract AI: defining and approving a contract for demo project")
    contract = APIContract(PROJECT, title="Demo API")
    contract.define_endpoint(
        "/hello", "GET", "Return a friendly greeting",
        response_schema={
            "type": "object",
            "properties": {"message": {"type": "string"}},
            "required": ["message"],
        },
        example_response={"message": "Hello from the mock server"},
    )
    orch.approve_api_contract(PROJECT, "demo-contract-v1", contract, approved_by="founder")
    print(f"Contract approved: GET /hello")
    print(f"Saved to: projects/{PROJECT}/artifacts/api_contract.json")

    # --- Step 2: Backend AI builds real code ---
    step(2, total_steps, "Backend AI: generating the Laravel controller method")
    if args.fake:
        backend_provider = FakeProvider(
            "<?php\n\nclass HelloController extends Controller {\n"
            "    public function index() {\n"
            "        return response()->json(['message' => 'Hello from the mock server']);\n"
            "    }\n}\n"
        )
    else:
        if not os.environ.get("CLAUDE_API_KEY"):
            print("No CLAUDE_API_KEY found in .env — run with --fake to try this without a real key,")
            print("or fill in CLAUDE_API_KEY in .env and try again.")
            sys.exit(1)
        backend_provider = None  # BackendAI lazily builds a real ClaudeProvider

    backend = BackendAI(REPO_ROOT, provider=backend_provider)
    backend_result = backend.build_endpoint(PROJECT, contract, "/hello", "GET")
    print(f"Generated: {backend_result['file_path']}")
    print("\n--- generated code ---")
    print(backend_result["code"])
    print("--- end generated code ---")

    # --- Step 3: Frontend AI builds against the mock server ---
    step(3, total_steps, "Frontend AI: generating a React component against the mock server")
    if args.fake:
        frontend_provider = FakeProvider(
            "export default function Hello() {\n"
            "  const [message, setMessage] = useState(null);\n"
            "  // fetch('/hello') against the mock server during development\n"
            "  return <div>{message || 'Loading...'}</div>;\n"
            "}\n"
        )
    else:
        frontend_provider = None

    frontend = FrontendAI(REPO_ROOT, provider=frontend_provider)
    frontend_result = frontend.build_component(PROJECT, contract, "/hello", "GET")
    print(f"Generated: {frontend_result['file_path']}")
    print("\n--- generated code ---")
    print(frontend_result["code"])
    print("--- end generated code ---")

    # --- Step 4: Integration testing ---
    step(4, total_steps, "Integration Testing AI: validating contract consistency + artifacts exist")
    report = orch.run_integration_tests(
        PROJECT, "demo-integration-1", contract, "/hello", "GET",
        backend_file=backend_result["file_path"], frontend_file=frontend_result["file_path"],
    )
    status = "PASSED" if report["passed"] else "FAILED"
    print(f"Result: {status}")
    for check in report["checks"]:
        mark = "✓" if check["passed"] else "✗"
        print(f"  {mark} {check['name']}: {check['detail']}")

    # --- Step 5: Git AI commits and (optionally) opens a PR ---
    step(5, total_steps, "Git AI: committing generated code" + (" and opening a PR" if args.open_pr else " (local only)"))
    if args.open_pr and not args.fake:
        if not os.environ.get("GITHUB_TOKEN"):
            print("--open-pr was passed but no GITHUB_TOKEN found in .env — committing locally only.")
            git_ai = GitAI(REPO_ROOT, pr_client=FakePRClient())
        else:
            git_ai = GitAI(REPO_ROOT, github_repo=os.environ.get("GITHUB_REPO"))
    else:
        git_ai = GitAI(REPO_ROOT, pr_client=FakePRClient())

    pr_result = orch.commit_and_open_pr(PROJECT, "demo-task-1", backend_result, git_ai=git_ai)
    print(f"Branch: {pr_result['branch']}")
    print(f"Commit: {pr_result['commit'][:8]}")
    print(f"PR: {pr_result['pr']['url']}")

    # --- Summary from Project Memory ---
    print("\n" + "=" * 60)
    print("Full pipeline complete. Project Memory now contains:")
    print("=" * 60)
    print(orch.memory(PROJECT).summary())


if __name__ == "__main__":
    main()
