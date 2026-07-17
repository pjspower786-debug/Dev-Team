"""
Integration Testing AI

Runs after Backend AI and Frontend AI both complete on the same endpoint.
Honest about its actual scope right now: this platform can't execute generated
PHP (Laravel) or JSX inside this Python environment, so "integration testing"
here means contract-consistency checks, not live request/response testing
against a running server:

  1. The contract's own example_response actually validates against its own
     response_schema (catches API Contract AI defining an internally
     inconsistent contract before anyone builds against it).
  2. Both a backend artifact and a frontend artifact actually exist on disk
     for the endpoint under test (catches one side never actually running).

Once Backend AI's generated code can actually be executed (a real Laravel
container, not just a written .php file), this should be extended to send a
real request and validate the real response via contract_validator.validate_response()
directly — that's the natural next step, not a redesign.

Produces a structured report, written to
projects/<project>/artifacts/test_reports/<task_id>.json, and records a summary
into Project Memory.
"""
import json
import time
from pathlib import Path

from core.api_contract import contract_validator
from core.memory.project_memory import ProjectMemory


class IntegrationTestAI:
    def __init__(self, repo_root):
        self.repo_root = Path(repo_root)

    def run(self, project: str, task_id: str, contract, path: str, method: str,
            backend_file: str = None, frontend_file: str = None) -> dict:
        checks = []

        # Check 1: contract internal consistency
        endpoint = contract.get_endpoint(path, method)
        example = endpoint.get("example_response")
        if example is not None:
            ok, error = contract_validator.validate_response(contract, path, method, example)
            checks.append({
                "name": "contract_example_matches_own_schema",
                "passed": ok,
                "detail": error or "example_response validates against response_schema",
            })
        else:
            checks.append({
                "name": "contract_example_matches_own_schema",
                "passed": True,
                "detail": "no example_response defined — nothing to check",
            })

        # Check 2: both sides actually produced an artifact
        checks.append({
            "name": "backend_artifact_exists",
            "passed": bool(backend_file and Path(backend_file).is_file()),
            "detail": backend_file or "no backend_file provided",
        })
        checks.append({
            "name": "frontend_artifact_exists",
            "passed": bool(frontend_file and Path(frontend_file).is_file()),
            "detail": frontend_file or "no frontend_file provided",
        })

        all_passed = all(c["passed"] for c in checks)

        report = {
            "project": project,
            "task_id": task_id,
            "endpoint": f"{method.upper()} {path}",
            "passed": all_passed,
            "checks": checks,
            "run_at": time.time(),
        }

        report_path = self.repo_root / "projects" / project / "artifacts" / "test_reports" / f"{task_id}.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2))

        status = "PASSED" if all_passed else "FAILED"
        failed_checks = [c["name"] for c in checks if not c["passed"]]
        summary = f"Integration test {status} for {method.upper()} {path} (task {task_id})"
        if failed_checks:
            summary += f" — failed: {', '.join(failed_checks)}"

        ProjectMemory(self.repo_root, project).add_decision(summary, source="integration-test-ai", task_id=task_id)

        report["report_path"] = str(report_path)
        return report
