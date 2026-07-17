"""
End-to-end tests for the Orchestrator flow, run against a temporary copy of the
real repo structure so nothing here pollutes the actual projects/ folder.
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from core.orchestrator.orchestrator import Orchestrator
from core.orchestrator.task_router import NoCapableAgentError


@pytest.fixture
def orch(tmp_path):
    """Copy the real repo into a temp dir so tests don't touch real project state."""
    dest = tmp_path / "dev-team"
    shutil.copytree(
        REPO_ROOT, dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
    )
    return Orchestrator(dest)


def test_registry_loads_real_agents(orch):
    assert "backend-ai" in orch.registry
    assert "jain-cto-ai" in orch.registry
    assert orch.registry["jain-cto-ai"]["owner"] == "my_chitti"


def test_backend_task_blocked_until_api_contract_approved(orch):
    record = orch.intake(
        project="hmis", task_id="add-login-endpoint", task_type="backend_ai",
        required_capability="authentication", summary="Add login endpoint",
    )
    assert record["state"] == "blocked"
    assert "api_contract_approved" in record["blocked_reason"]


def test_backend_task_unblocks_once_dependency_satisfied(orch):
    # Simulate API Contract AI already having shipped and satisfied its flag
    orch.state_manager.set_state(
        "hmis", "api-contract-v1", "shipped", satisfies_flag="api_contract_approved"
    )

    record = orch.intake(
        project="hmis", task_id="add-login-endpoint-2", task_type="backend_ai",
        required_capability="authentication", summary="Add login endpoint",
    )
    assert record["state"] == "not_started"


def test_dispatch_routes_correctly_but_reports_stub_honestly(orch):
    """database-architect-ai is still a genuine docstring stub — this confirms
    dispatch() reports that honestly rather than pretending to run it."""
    orch.state_manager.set_state("hmis", "requirements-v1", "shipped", satisfies_flag="requirements_approved")
    orch.intake(
        project="hmis", task_id="design-patients-table", task_type="database_ai",
        required_capability="mysql_schema", summary="Design patients table schema",
    )
    result = orch.dispatch("hmis", "design-patients-table")

    assert result["routed_to"] == "database-architect-ai"
    assert "isn't implemented yet" in result["dispatch_result"]

    final_state = orch.state_manager.get_state("hmis", "design-patients-table")
    assert final_state["state"] == "blocked"


def test_dispatch_actually_runs_for_a_genuinely_implemented_agent(orch):
    """backend-ai is real now (agents/backend/backend_ai.py) — confirms dispatch()
    correctly distinguishes 'implemented' from 'stub' rather than always saying stub."""
    orch.state_manager.set_state("hmis", "api-contract-v1", "shipped", satisfies_flag="api_contract_approved")
    orch.intake(
        project="hmis", task_id="add-billing", task_type="backend_ai",
        required_capability="billing", summary="Add billing module",
    )
    result = orch.dispatch("hmis", "add-billing")

    assert result["routed_to"] == "backend-ai"
    assert result["dispatch_result"] == "dispatched to 'backend-ai'"

    final_state = orch.state_manager.get_state("hmis", "add-billing")
    assert final_state["state"] == "in_progress"


def test_dispatch_raises_no_capable_agent_for_unknown_capability(orch):
    orch.state_manager.set_state("hmis", "api-contract-v1", "shipped", satisfies_flag="api_contract_approved")
    orch.intake(
        project="hmis", task_id="quantum-thing", task_type="backend_ai",
        required_capability="quantum_computing", summary="Nonsense capability",
    )
    result = orch.dispatch("hmis", "quantum-thing")
    assert "routing failed" in result["dispatch_result"]


def test_approval_gate_triggers_for_db_migration_and_records_pending(orch):
    orch.intake(
        project="hmis", task_id="add-patient-table", task_type="db_migration",
        required_capability="mysql_schema", summary="Add patients table",
    )
    # db_migration isn't in DEPENDENCY_RULES, so can_start() has nothing to check -> not_started
    result = orch.dispatch("hmis", "add-patient-table")

    assert result["dispatch_result"] == "awaiting human approval"
    approval = orch.approval_manager.get_status("hmis", "add-patient-table")
    assert approval["status"] == "pending"

    # Human approves
    decided = orch.approval_manager.approve("hmis", "add-patient-table", decided_by="founder")
    assert decided["status"] == "approved"


def test_conflict_resolver_logs_and_routes_high_stakes_to_human(orch):
    record = orch.conflict_resolver.resolve(
        project="hmis", task_id="cache-vs-security",
        positions=[
            {"agent_id": "performance-ai", "position": "aggressive caching", "tradeoffs": "faster reads"},
            {"agent_id": "security-ai", "position": "no caching on PHI", "tradeoffs": "slower, safer"},
        ],
        high_stakes=True,
    )
    assert record["routed_to"] == "human_approval_gate"

    log_path = orch.repo_root / "projects" / "hmis" / "logs" / "conflicts.jsonl"
    assert log_path.exists()
    logged = json.loads(log_path.read_text().strip().splitlines()[-1])
    assert logged["task_id"] == "cache-vs-security"


def test_conflict_resolution_is_recorded_in_project_memory(orch):
    orch.conflict_resolver.resolve(
        project="hmis", task_id="cache-vs-security-2",
        positions=[
            {"agent_id": "performance-ai", "position": "aggressive caching", "tradeoffs": "faster reads"},
            {"agent_id": "security-ai", "position": "no caching on PHI", "tradeoffs": "slower, safer"},
        ],
        high_stakes=True,
    )
    decisions = orch.memory("hmis").get("decisions")
    assert any("cache-vs-security-2" in d["content"] for d in decisions)


def test_approval_requirement_is_recorded_in_project_memory(orch):
    orch.intake(
        project="hmis", task_id="add-payment-table", task_type="db_migration",
        required_capability="mysql_schema", summary="Add payments table",
    )
    orch.dispatch("hmis", "add-payment-table")

    decisions = orch.memory("hmis").get("decisions")
    assert any("add-payment-table" in d["content"] for d in decisions)


def test_memory_is_one_instance_per_project(orch):
    mem_hmis = orch.memory("hmis")
    mem_school = orch.memory("school_erp")
    mem_hmis.add_requirement("HMIS-only requirement")
    assert mem_hmis.get("requirements")
    assert not mem_school.get("requirements")
    # Same project returns the same cached instance, not a fresh one
    assert orch.memory("hmis") is mem_hmis


def test_approving_api_contract_unlocks_backend_and_frontend_in_parallel(orch):
    """
    The actual point of the whole controlled-parallelism design: before the
    contract is approved, both Backend AI and Frontend AI tasks are blocked.
    Approving it once unblocks both simultaneously — Frontend doesn't wait for
    Backend to finish, it waits for the contract, same as Backend does.
    """
    from core.api_contract.api_contract import APIContract

    contract = APIContract("hmis", title="HMIS API")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        response_schema={"type": "object", "properties": {"token": {"type": "string"}}},
        example_response={"token": "mock-jwt"},
    )

    backend_task = orch.intake(
        project="hmis", task_id="build-login-backend", task_type="backend_ai",
        required_capability="authentication", summary="Build real login endpoint",
    )
    frontend_task = orch.intake(
        project="hmis", task_id="build-login-frontend", task_type="frontend_ai",
        required_capability="forms", summary="Build login form against mock",
    )
    assert backend_task["state"] == "blocked"
    assert frontend_task["state"] == "blocked"

    orch.approve_api_contract("hmis", "api-contract-v1", contract, approved_by="jain-cto-ai")

    # Both re-checked via a fresh intake call (simulating the Orchestrator re-evaluating
    # blocked tasks after a dependency clears)
    backend_recheck = orch.intake(
        project="hmis", task_id="build-login-backend", task_type="backend_ai",
        required_capability="authentication", summary="Build real login endpoint",
    )
    frontend_recheck = orch.intake(
        project="hmis", task_id="build-login-frontend", task_type="frontend_ai",
        required_capability="forms", summary="Build login form against mock",
    )
    assert backend_recheck["state"] == "not_started"
    assert frontend_recheck["state"] == "not_started"

    # And the approval is durably recorded in project memory, not just in the task state
    api_refs = orch.memory("hmis").get("api_contracts")
    assert any("approved by jain-cto-ai" in r["content"] for r in api_refs)


def test_full_pipeline_contract_to_pr(orch):
    """
    The actual end-to-end scenario every prior step was built toward: approve a
    contract, build backend + frontend against it in parallel, integration-test
    the result, and hand off to Git AI for a PR — all through the Orchestrator,
    each step depending correctly on the last.
    """
    from core.api_contract.api_contract import APIContract
    from agents.backend.backend_ai import BackendAI
    from agents.frontend.frontend_ai import FrontendAI

    class FakeProvider:
        def __init__(self, response):
            self.response = response

        def generate(self, prompt, system=None, max_tokens=4096):
            return self.response

    class FakePRClient:
        def create_pr(self, branch, base, title, body, repo=None):
            return {"number": 7, "url": "https://github.com/fake/repo/pull/7"}

    # 1. Contract approved -> unlocks Backend + Frontend
    contract = APIContract("hmis", title="HMIS API")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        response_schema={"type": "object", "properties": {"token": {"type": "string"}}, "required": ["token"]},
        example_response={"token": "mock-jwt"},
    )
    orch.approve_api_contract("hmis", "api-contract-v1", contract, approved_by="jain-cto-ai")

    # 2. Backend + Frontend build in parallel against the same approved contract
    backend = BackendAI(orch.repo_root, provider=FakeProvider("<?php // real login controller"))
    frontend = FrontendAI(orch.repo_root, provider=FakeProvider("export default function Login() {}"))

    backend_result = backend.build_endpoint("hmis", contract, "/auth/login", "POST")
    frontend_result = frontend.build_component("hmis", contract, "/auth/login", "POST")

    # 3. Integration testing validates both sides landed correctly
    report = orch.run_integration_tests(
        "hmis", "integration-login", contract, "/auth/login", "POST",
        backend_file=backend_result["file_path"], frontend_file=frontend_result["file_path"],
    )
    assert report["passed"] is True
    assert "integration_testing_complete" in orch.state_manager.completed_states("hmis")

    # 4. Git AI takes the backend result to a PR
    from agents.git.git_ai.git_ai import GitAI
    git_ai = GitAI(orch.repo_root, pr_client=FakePRClient())
    pr_result = orch.commit_and_open_pr("hmis", "task-login-backend", backend_result, git_ai=git_ai)

    assert pr_result["pr"]["number"] == 7
    final_state = orch.state_manager.get_state("hmis", "task-login-backend")
    assert final_state["state"] == "in_review"

    # 5. The whole story is durably recorded in Project Memory, not just in task state
    decisions = orch.memory("hmis").get("decisions")
    decision_sources = {d["source"] for d in decisions}
    assert {"backend-ai", "frontend-ai", "integration-test-ai", "git-ai"}.issubset(decision_sources)
