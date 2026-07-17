"""
Tests for Backend AI. Uses a FakeProvider instead of ClaudeProvider — this
tests that BackendAI builds the right prompt and correctly handles whatever
a Provider returns, not whether Anthropic's API is reachable.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from agents.backend.backend_ai import BackendAI
from core.api_contract.api_contract import APIContract
from core.memory.project_memory import ProjectMemory


class FakeProvider:
    """Deterministic stand-in for ClaudeProvider — records what it was asked,
    returns a fixed, recognizable response instead of calling any network."""
    def __init__(self, response="<?php // fake generated controller method"):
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
        example_response={"token": "mock-jwt"},
    )
    contract.approve(approved_by="jain-cto-ai")
    return contract


def test_refuses_to_build_against_unapproved_contract(tmp_path):
    contract = APIContract("hmis")
    contract.define_endpoint("/x", "GET", "unapproved endpoint")
    backend = BackendAI(tmp_path, provider=FakeProvider())
    with pytest.raises(RuntimeError):
        backend.build_endpoint("hmis", contract, "/x", "GET")


def test_build_endpoint_writes_code_file(tmp_path):
    fake = FakeProvider(response="<?php class LoginController { /* real-looking code */ }")
    backend = BackendAI(tmp_path, provider=fake)
    contract = approved_contract()

    result = backend.build_endpoint("hmis", contract, "/auth/login", "POST")

    file_path = Path(result["file_path"])
    assert file_path.exists()
    assert file_path.read_text() == fake.response
    assert file_path.name == "post_auth_login.php"


def test_prompt_includes_endpoint_and_schema_details(tmp_path):
    fake = FakeProvider()
    backend = BackendAI(tmp_path, provider=fake)
    contract = approved_contract()

    backend.build_endpoint("hmis", contract, "/auth/login", "POST")

    assert len(fake.calls) == 1
    prompt = fake.calls[0]["prompt"]
    assert "/auth/login" in prompt
    assert "POST" in prompt
    assert "token" in prompt  # from response_schema
    assert fake.calls[0]["system"]  # system prompt was actually passed, not None


def test_build_endpoint_records_decision_in_project_memory(tmp_path):
    backend = BackendAI(tmp_path, provider=FakeProvider())
    contract = approved_contract()

    backend.build_endpoint("hmis", contract, "/auth/login", "POST")

    memory = ProjectMemory(tmp_path, "hmis")
    decisions = memory.get("decisions")
    assert any("Backend AI implemented POST /auth/login" in d["content"] for d in decisions)


def test_provider_defaults_lazily_to_claude_and_fails_without_api_key(tmp_path, monkeypatch):
    """Confirms BackendAI doesn't eagerly construct ClaudeProvider at init time
    (so tests without a provider= override don't accidentally need an API key
    unless they actually call the LLM), and that the real failure mode is clear."""
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    backend = BackendAI(tmp_path)  # no provider injected
    contract = approved_contract()

    with pytest.raises(ValueError, match="No Claude API key found"):
        backend.build_endpoint("hmis", contract, "/auth/login", "POST")
