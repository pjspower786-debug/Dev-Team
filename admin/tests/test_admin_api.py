"""
Tests for the Admin UI's API layer. Uses FastAPI's TestClient — real HTTP
requests against the real app, no mocking of FastAPI itself. Runs against a
temp copy of the repo so it never touches real project data.
"""
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def client(tmp_path, monkeypatch):
    dest = tmp_path / "dev-team"
    shutil.copytree(REPO_ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))

    # admin/app.py computes REPO_ROOT from its own file location at import time,
    # so point it at the temp copy instead of re-importing (which Python would
    # cache) — patch the module-level constant directly after import.
    import admin.app as admin_app
    monkeypatch.setattr(admin_app, "REPO_ROOT", dest)
    monkeypatch.setattr(admin_app.orch, "repo_root", dest)
    monkeypatch.setattr(admin_app.orch.state_manager, "repo_root", dest)
    monkeypatch.setattr(admin_app.orch.approval_manager, "repo_root", dest)

    return TestClient(admin_app.app)


def test_list_projects_returns_real_project_folders(client):
    response = client.get("/api/projects")
    assert response.status_code == 200
    projects = response.json()["projects"]
    assert "hmis" in projects
    assert "school_erp" in projects


def test_project_overview_returns_expected_shape(client):
    response = client.get("/api/projects/hmis/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["project"] == "hmis"
    assert "state_counts" in data
    assert "memory_summary" in data


def test_agents_endpoint_reports_implemented_and_stub_agents_correctly(client):
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = {a["id"]: a for a in response.json()["agents"]}
    assert agents["backend-ai"]["implemented"] is True
    assert agents["database-architect-ai"]["implemented"] is False


def test_approve_rejects_nonexistent_task_with_404(client):
    response = client.post("/api/projects/hmis/approvals/nonexistent-task/approve")
    assert response.status_code == 404


def test_full_approval_flow_through_the_api(client, monkeypatch):
    import admin.app as admin_app

    # Create a real pending approval the same way the Orchestrator would
    admin_app.orch.approval_manager.request_approval(
        "hmis", "api-test-task", "db_migration", "Add a test table"
    )

    list_response = client.get("/api/projects/hmis/approvals")
    pending = [a for a in list_response.json()["approvals"] if a["status"] == "pending"]
    assert any(a["task_id"] == "api-test-task" for a in pending)

    approve_response = client.post("/api/projects/hmis/approvals/api-test-task/approve?decided_by=tester")
    assert approve_response.status_code == 200
    assert approve_response.json()["status"] == "approved"
    assert approve_response.json()["decided_by"] == "tester"


def test_static_frontend_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Dev Team" in response.text


# --- Project CRUD ---

def test_create_project_via_api(client):
    response = client.post("/api/projects", data={"name": "api_created_project", "template_type": "_base"})
    assert response.status_code == 200
    assert response.json()["project_name"] == "api_created_project"


def test_create_project_rejects_duplicate_via_api(client):
    client.post("/api/projects", data={"name": "dup_via_api", "template_type": "_base"})
    response = client.post("/api/projects", data={"name": "dup_via_api", "template_type": "_base"})
    assert response.status_code == 400


def test_update_project_config_via_api(client):
    client.post("/api/projects", data={"name": "editable_proj", "template_type": "_base"})
    response = client.patch("/api/projects/editable_proj/config", json={"description": "edited via API"})
    assert response.status_code == 200
    assert response.json()["description"] == "edited via API"


def test_delete_project_requires_confirm_query_param(client):
    client.post("/api/projects", data={"name": "to_delete", "template_type": "_base"})
    refused = client.delete("/api/projects/to_delete")
    assert refused.status_code == 400

    confirmed = client.delete("/api/projects/to_delete?confirm=true")
    assert confirmed.status_code == 200


def test_export_then_import_roundtrip_via_api(client):
    client.post("/api/projects", data={"name": "export_me", "template_type": "hmis"})
    client.patch("/api/projects/export_me/config", json={"description": "roundtrip content"})

    export_response = client.get("/api/projects/export_me/export")
    assert export_response.status_code == 200
    assert export_response.headers["content-type"] == "application/zip"

    import_response = client.post(
        "/api/projects/import",
        data={"name": "imported_copy", "overwrite": "false"},
        files={"file": ("export_me.zip", export_response.content, "application/zip")},
    )
    assert import_response.status_code == 200
    assert import_response.json()["description"] == "roundtrip content"


def test_templates_endpoint_lists_real_templates(client):
    response = client.get("/api/templates")
    templates = response.json()["templates"]
    assert "hmis" in templates
    assert "_base" in templates


# --- Chat ---

def test_chat_endpoint_requires_api_key_and_fails_clearly_without_one(client, monkeypatch):
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    response = client.post("/api/projects/hmis/chat", data={"message": "hello"})
    assert response.status_code == 503
    assert "API key" in response.json()["detail"]


def test_chat_finalize_fails_clearly_with_no_conversation_yet(client):
    response = client.post("/api/projects/hmis/chat/finalize")
    # No CLAUDE_API_KEY in this test env, and no chat history either —
    # either failure mode is acceptable, but it must not be a 500.
    assert response.status_code in (400, 503)


def test_chat_history_endpoint_returns_empty_list_for_fresh_project(client):
    response = client.get("/api/projects/hmis/chat/history")
    assert response.status_code == 200
    assert response.json()["history"] == []
