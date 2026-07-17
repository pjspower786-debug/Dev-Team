"""Tests for Frontend AI — mirrors test_backend_ai.py's approach: FakeProvider, no network."""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from agents.frontend.frontend_ai import FrontendAI
from core.api_contract.api_contract import APIContract
from core.memory.project_memory import ProjectMemory


class FakeProvider:
    def __init__(self, response="export default function Fake() { return null; }"):
        self.response = response
        self.calls = []

    def generate(self, prompt, system=None, max_tokens=4096):
        self.calls.append({"prompt": prompt, "system": system})
        return self.response


def approved_contract(project="hmis"):
    contract = APIContract(project, title=f"{project} API")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        request_schema={"type": "object", "properties": {"email": {"type": "string"}}},
        response_schema={"type": "object", "properties": {"token": {"type": "string"}}},
        example_response={"token": "mock-jwt-abc123"},
    )
    contract.approve(approved_by="jain-cto-ai")
    return contract


def test_refuses_to_build_against_unapproved_contract(tmp_path):
    contract = APIContract("hmis")
    contract.define_endpoint("/x", "GET", "unapproved endpoint")
    frontend = FrontendAI(tmp_path, provider=FakeProvider())
    with pytest.raises(RuntimeError):
        frontend.build_component("hmis", contract, "/x", "GET")


def test_build_component_writes_jsx_file_with_capitalized_name(tmp_path):
    fake = FakeProvider(response="export default function LoginPage() { /* real component */ }")
    frontend = FrontendAI(tmp_path, provider=fake)
    contract = approved_contract()

    result = frontend.build_component("hmis", contract, "/auth/login", "POST")

    file_path = Path(result["file_path"])
    assert file_path.exists()
    assert file_path.read_text() == fake.response
    assert file_path.name == "AuthLogin.jsx"


def test_prompt_includes_mock_example_response_not_just_schema(tmp_path):
    """The actual point of Frontend AI: it should build against the concrete
    mock example, not just an abstract schema, since that's what it can
    actually run/test against before Backend AI exists."""
    fake = FakeProvider()
    frontend = FrontendAI(tmp_path, provider=fake)
    contract = approved_contract()

    frontend.build_component("hmis", contract, "/auth/login", "POST")

    prompt = fake.calls[0]["prompt"]
    assert "mock-jwt-abc123" in prompt
    assert "mock server" in prompt.lower()


def test_build_component_records_decision_mentioning_mock_server(tmp_path):
    frontend = FrontendAI(tmp_path, provider=FakeProvider())
    contract = approved_contract()

    frontend.build_component("hmis", contract, "/auth/login", "POST")

    memory = ProjectMemory(tmp_path, "hmis")
    decisions = memory.get("decisions")
    matching = [d for d in decisions if "Frontend AI implemented" in d["content"]]
    assert len(matching) == 1
    assert "mock server" in matching[0]["content"]


def test_backend_and_frontend_can_build_against_same_contract_independently(tmp_path):
    """The actual parallel-development scenario: both agents work off the same
    approved contract without needing to coordinate with each other directly."""
    from agents.backend.backend_ai import BackendAI

    contract = approved_contract()
    backend = BackendAI(tmp_path, provider=FakeProvider(response="<?php // backend"))
    frontend = FrontendAI(tmp_path, provider=FakeProvider(response="// frontend"))

    backend_result = backend.build_endpoint("hmis", contract, "/auth/login", "POST")
    frontend_result = frontend.build_component("hmis", contract, "/auth/login", "POST")

    assert Path(backend_result["file_path"]).exists()
    assert Path(frontend_result["file_path"]).exists()
    assert backend_result["file_path"] != frontend_result["file_path"]
