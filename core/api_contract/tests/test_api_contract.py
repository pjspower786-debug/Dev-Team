"""Tests for API Contract AI: the domain object, swagger generation, validation, and the mock server."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from core.api_contract.api_contract import APIContract
from core.api_contract import swagger_generator, contract_validator, mock_server


LOGIN_REQUEST_SCHEMA = {
    "type": "object",
    "properties": {"email": {"type": "string"}, "password": {"type": "string"}},
    "required": ["email", "password"],
}
LOGIN_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"token": {"type": "string"}, "user_id": {"type": "integer"}},
    "required": ["token", "user_id"],
}
LOGIN_EXAMPLE = {"token": "mock-jwt-token", "user_id": 1}


def build_sample_contract():
    contract = APIContract("hmis", title="HMIS API")
    contract.define_endpoint(
        "/auth/login", "POST", "Log in a user",
        request_schema=LOGIN_REQUEST_SCHEMA,
        response_schema=LOGIN_RESPONSE_SCHEMA,
        example_response=LOGIN_EXAMPLE,
    )
    contract.define_endpoint(
        "/patients", "GET", "List patients",
        response_schema={"type": "array", "items": {"type": "object"}},
        example_response=[{"id": 1, "name": "Test Patient"}],
    )
    return contract


# --- Domain object ---

def test_define_endpoint_and_retrieve():
    contract = build_sample_contract()
    endpoint = contract.get_endpoint("/auth/login", "post")  # case-insensitive method
    assert endpoint["summary"] == "Log in a user"


def test_cannot_add_endpoints_after_approval():
    contract = build_sample_contract()
    contract.approve(approved_by="jain-cto-ai")
    with pytest.raises(RuntimeError):
        contract.define_endpoint("/extra", "GET", "too late")


def test_cannot_approve_empty_contract():
    contract = APIContract("empty_project")
    with pytest.raises(RuntimeError):
        contract.approve(approved_by="jain-cto-ai")


def test_save_and_load_roundtrip(tmp_path):
    contract = build_sample_contract()
    contract.approve(approved_by="jain-cto-ai")
    contract.save(tmp_path)

    loaded = APIContract.load(tmp_path, "hmis")
    assert loaded.approved is True
    assert loaded.approved_by == "jain-cto-ai"
    assert len(loaded.endpoints) == 2


def test_load_raises_if_never_saved(tmp_path):
    with pytest.raises(FileNotFoundError):
        APIContract.load(tmp_path, "nonexistent_project")


# --- Swagger generation ---

def test_swagger_generates_valid_openapi_structure():
    contract = build_sample_contract()
    spec = swagger_generator.generate(contract)
    assert spec["openapi"] == "3.0.3"
    assert "/auth/login" in spec["paths"]
    assert "post" in spec["paths"]["/auth/login"]
    assert spec["paths"]["/auth/login"]["post"]["requestBody"]["content"]["application/json"]["schema"] == LOGIN_REQUEST_SCHEMA


# --- Contract validation ---

def test_validate_request_accepts_valid_payload():
    contract = build_sample_contract()
    ok, error = contract_validator.validate_request(contract, "/auth/login", "POST", {"email": "a@b.com", "password": "x"})
    assert ok is True


def test_validate_request_rejects_missing_required_field():
    contract = build_sample_contract()
    ok, error = contract_validator.validate_request(contract, "/auth/login", "POST", {"email": "a@b.com"})
    assert ok is False
    assert "password" in error


def test_validate_response_catches_backend_drifting_from_contract():
    """The actual point of this whole system: catch Backend AI's real response
    drifting from what Frontend AI was promised."""
    contract = build_sample_contract()
    backend_actual_response = {"token": "real-jwt", "user_id": "not-an-integer"}  # wrong type
    ok, error = contract_validator.validate_response(contract, "/auth/login", "POST", backend_actual_response)
    assert ok is False


# --- Mock server ---

def test_mock_server_serves_example_response():
    contract = build_sample_contract()
    app = mock_server.build_mock_app(contract)
    client = TestClient(app)

    response = client.post("/auth/login", json={"email": "a@b.com", "password": "x"})
    assert response.status_code == 200
    assert response.json() == LOGIN_EXAMPLE


def test_mock_server_serves_get_endpoint():
    contract = build_sample_contract()
    app = mock_server.build_mock_app(contract)
    client = TestClient(app)

    response = client.get("/patients")
    assert response.status_code == 200
    assert response.json() == [{"id": 1, "name": "Test Patient"}]
