"""Tests for Integration Testing AI — contract-consistency checks, honest about current scope."""
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT))

from agents.testing.integration_test_ai.integration_test_ai import IntegrationTestAI
from core.api_contract.api_contract import APIContract
from core.memory.project_memory import ProjectMemory


def contract_with_consistent_example():
    contract = APIContract("hmis")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        response_schema={"type": "object", "properties": {"token": {"type": "string"}}, "required": ["token"]},
        example_response={"token": "mock-jwt"},
    )
    contract.approve(approved_by="jain-cto-ai")
    return contract


def contract_with_inconsistent_example():
    """API Contract AI made a mistake: the example doesn't match its own schema."""
    contract = APIContract("hmis")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        response_schema={"type": "object", "properties": {"token": {"type": "string"}}, "required": ["token"]},
        example_response={"wrong_field": 123},
    )
    contract.approve(approved_by="jain-cto-ai")
    return contract


def test_passes_when_contract_consistent_and_both_artifacts_exist(tmp_path):
    backend_file = tmp_path / "backend.php"
    frontend_file = tmp_path / "frontend.jsx"
    backend_file.write_text("<?php")
    frontend_file.write_text("// jsx")

    tester = IntegrationTestAI(tmp_path)
    report = tester.run(
        "hmis", "task-1", contract_with_consistent_example(), "/auth/login", "POST",
        backend_file=str(backend_file), frontend_file=str(frontend_file),
    )

    assert report["passed"] is True
    assert all(c["passed"] for c in report["checks"])


def test_fails_when_contract_example_contradicts_its_own_schema(tmp_path):
    tester = IntegrationTestAI(tmp_path)
    report = tester.run(
        "hmis", "task-2", contract_with_inconsistent_example(), "/auth/login", "POST",
        backend_file=None, frontend_file=None,
    )

    assert report["passed"] is False
    check = next(c for c in report["checks"] if c["name"] == "contract_example_matches_own_schema")
    assert check["passed"] is False


def test_fails_when_backend_artifact_missing(tmp_path):
    frontend_file = tmp_path / "frontend.jsx"
    frontend_file.write_text("// jsx")

    tester = IntegrationTestAI(tmp_path)
    report = tester.run(
        "hmis", "task-3", contract_with_consistent_example(), "/auth/login", "POST",
        backend_file=None, frontend_file=str(frontend_file),
    )

    assert report["passed"] is False
    check = next(c for c in report["checks"] if c["name"] == "backend_artifact_exists")
    assert check["passed"] is False


def test_report_is_written_to_disk(tmp_path):
    tester = IntegrationTestAI(tmp_path)
    report = tester.run("hmis", "task-4", contract_with_consistent_example(), "/auth/login", "POST")

    report_path = Path(report["report_path"])
    assert report_path.is_file()
    saved = json.loads(report_path.read_text())
    assert saved["task_id"] == "task-4"


def test_records_summary_in_project_memory(tmp_path):
    tester = IntegrationTestAI(tmp_path)
    tester.run("hmis", "task-5", contract_with_inconsistent_example(), "/auth/login", "POST")

    memory = ProjectMemory(tmp_path, "hmis")
    decisions = memory.get("decisions")
    assert any("FAILED" in d["content"] and "task-5" in d["content"] for d in decisions)
