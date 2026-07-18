"""
Admin UI — the first pieces of the V4 control layer: Dashboard, Approval Gate
UI, and basic Operations visibility. Deliberately NOT the full 18-volume SaaS
vision (no orgs, billing, wallet, multi-tenant) — see ARCHITECTURE.md's
roadmap. This is a UI on top of what V3 already built, for one operator
(you) running one org's projects.

Run locally (Windows PowerShell, macOS, or Linux — no difference):
    python admin/app.py
Then open http://localhost:8420 in a browser.

This talks directly to the same core/ modules the Orchestrator uses — it's a
view and one write action (approve/reject) on existing data, not a separate
system with its own state.
"""
import sys
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from core.orchestrator.orchestrator import Orchestrator
from core.dashboard.dashboard import list_projects, project_overview, agents_overview
from core.dashboard.project_manager import (
    create_project, update_project_config, delete_project,
    export_project, import_project, get_project_config,
    available_templates, ProjectError,
)
from core.leadership.cto import load_cto_for_project

app = FastAPI(title="Dev Team Admin UI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

orch = Orchestrator(REPO_ROOT)


@app.get("/api/projects")
def api_list_projects():
    return {"projects": list_projects(REPO_ROOT)}


@app.get("/api/projects/{project}/overview")
def api_project_overview(project: str):
    return project_overview(REPO_ROOT, project, orch.state_manager, orch.approval_manager, orch.memory)


@app.get("/api/projects/{project}/tasks")
def api_project_tasks(project: str):
    return {"tasks": orch.state_manager.list_tasks(project)}


@app.get("/api/projects/{project}/approvals")
def api_project_approvals(project: str):
    approvals_dir = REPO_ROOT / "projects" / project / "approvals"
    if not approvals_dir.is_dir():
        return {"approvals": []}
    return {"approvals": [json.loads(f.read_text()) for f in sorted(approvals_dir.glob("*.json"))]}


@app.post("/api/projects/{project}/approvals/{task_id}/approve")
def api_approve(project: str, task_id: str, decided_by: str = "admin-ui"):
    try:
        return orch.approval_manager.approve(project, task_id, decided_by=decided_by)
    except FileNotFoundError:
        raise HTTPException(404, f"No pending approval for {project}/{task_id}")


@app.post("/api/projects/{project}/approvals/{task_id}/reject")
def api_reject(project: str, task_id: str, decided_by: str = "admin-ui", reason: str = ""):
    try:
        return orch.approval_manager.reject(project, task_id, decided_by=decided_by, reason=reason)
    except FileNotFoundError:
        raise HTTPException(404, f"No pending approval for {project}/{task_id}")


@app.get("/api/projects/{project}/memory")
def api_project_memory(project: str):
    return orch.memory(project).get_all()


@app.get("/api/agents")
def api_agents():
    return {"agents": agents_overview(orch.registry, orch.agent_is_implemented)}


# --- Project management ---

@app.get("/api/templates")
def api_templates():
    return {"templates": available_templates(REPO_ROOT)}


@app.post("/api/projects")
def api_create_project(name: str = Form(...), template_type: str = Form("_base")):
    try:
        config = create_project(REPO_ROOT, name, template_type=template_type)
    except ProjectError as e:
        raise HTTPException(400, str(e))
    return config


@app.get("/api/projects/{project}/config")
def api_get_project_config(project: str):
    try:
        return get_project_config(REPO_ROOT, project)
    except ProjectError as e:
        raise HTTPException(404, str(e))


@app.patch("/api/projects/{project}/config")
def api_update_project_config(project: str, updates: dict):
    try:
        return update_project_config(REPO_ROOT, project, updates)
    except ProjectError as e:
        raise HTTPException(404, str(e))


@app.delete("/api/projects/{project}")
def api_delete_project(project: str, confirm: bool = False):
    try:
        delete_project(REPO_ROOT, project, confirm=confirm)
    except ProjectError as e:
        raise HTTPException(400, str(e))
    return {"deleted": project}


@app.get("/api/projects/{project}/export")
def api_export_project(project: str):
    try:
        zip_bytes = export_project(REPO_ROOT, project)
    except ProjectError as e:
        raise HTTPException(404, str(e))
    return Response(
        content=zip_bytes, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{project}.zip"'},
    )


@app.post("/api/projects/import")
async def api_import_project(name: str = Form(...), overwrite: bool = Form(False), file: UploadFile = File(...)):
    zip_bytes = await file.read()
    try:
        return import_project(REPO_ROOT, name, zip_bytes, overwrite=overwrite)
    except ProjectError as e:
        raise HTTPException(400, str(e))


# --- Chat with the project's CTO AI instance ---

@app.get("/api/projects/{project}/chat/history")
def api_chat_history(project: str):
    notes = orch.memory(project).get("meeting_notes")
    return {"history": notes}


@app.post("/api/projects/{project}/chat")
def api_chat(project: str, message: str = Form(...)):
    try:
        cto = load_cto_for_project(REPO_ROOT, project)
    except ValueError as e:
        raise HTTPException(400, str(e))

    try:
        reply = cto.chat(project, message)
    except ValueError as e:  # e.g. no CLAUDE_API_KEY
        raise HTTPException(503, str(e))

    return {"reply": reply, "cto_name": cto.name}


@app.post("/api/projects/{project}/chat/finalize")
def api_chat_finalize(project: str):
    try:
        cto = load_cto_for_project(REPO_ROOT, project)
    except ValueError as e:
        raise HTTPException(400, str(e))

    try:
        result = cto.compile_spec(project)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    except ValueError as e:  # no CLAUDE_API_KEY
        raise HTTPException(503, str(e))

    approval = orch.approval_manager.request_approval(
        project, result["task_id"], "spec_approval",
        summary=f"Spec compiled from chat with {cto.name}, ready for review: {Path(result['spec_path']).name}",
    )

    return {**result, "approval": approval}


# Static frontend mounted last so it doesn't shadow the /api/* routes above
app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    print("Admin UI running at http://localhost:8420")
    uvicorn.run(app, host="127.0.0.1", port=8420)
