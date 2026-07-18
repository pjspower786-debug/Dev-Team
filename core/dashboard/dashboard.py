"""
Dashboard AI

Read-only data-gathering for the Admin UI (admin/app.py). Kept separate from
the web layer on purpose: this module has no FastAPI/HTTP dependency, so it's
just as usable from a future CLI, a script, or tests, as it is from the web app.

Talks to the same core/ modules the Orchestrator uses (StateManager,
ApprovalManager, TaskRouter's registry, ProjectMemory) — this is a view on
existing data, not a separate system with its own state.
"""
import json
from pathlib import Path


def list_projects(repo_root) -> list:
    projects_dir = Path(repo_root) / "projects"
    if not projects_dir.is_dir():
        return []
    return sorted(
        p.name for p in projects_dir.iterdir()
        if p.is_dir() and not p.name.startswith("_") and not p.name.startswith(".")
    )


def project_overview(repo_root, project: str, state_manager, approval_manager, project_memory) -> dict:
    """
    One call for everything a dashboard screen needs about a project: task
    counts by state, pending approvals, and a memory summary — instead of a
    frontend needing to know about StateManager/ApprovalManager/ProjectMemory
    as separate concepts.
    """
    tasks = state_manager.list_tasks(project)
    state_counts = {}
    for task in tasks:
        state_counts[task["state"]] = state_counts.get(task["state"], 0) + 1

    approvals_dir = Path(repo_root) / "projects" / project / "approvals"
    pending_approvals = []
    if approvals_dir.is_dir():
        for f in sorted(approvals_dir.glob("*.json")):
            record = json.loads(f.read_text())
            if record.get("status") == "pending":
                pending_approvals.append(record)

    return {
        "project": project,
        "task_count": len(tasks),
        "state_counts": state_counts,
        "pending_approvals": pending_approvals,
        "recent_tasks": sorted(tasks, key=lambda t: t.get("updated_at", 0), reverse=True)[:10],
        "memory_summary": project_memory(project).summary(max_per_category=3),
    }


def agents_overview(registry: dict, agent_is_implemented) -> list:
    """
    registry: from TaskRouter.load_registry()
    agent_is_implemented: Orchestrator.agent_is_implemented, passed in rather
    than imported, so this module doesn't need to construct a full Orchestrator
    just to check implementation status.
    """
    agents = []
    for agent_id, manifest in sorted(registry.items()):
        agents.append({
            "id": agent_id,
            "name": manifest.get("name"),
            "role": manifest.get("role"),
            "owner": manifest.get("owner", "platform"),
            "capabilities": manifest.get("capabilities", []),
            "dependencies": manifest.get("dependencies", []),
            "implemented": agent_is_implemented(manifest),
        })
    return agents
