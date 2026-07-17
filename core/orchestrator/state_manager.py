"""
Tracks task state per agent per task:
not_started | in_progress | blocked | in_review | approved | shipped

Persists to projects/<project>/tasks/<task_id>.json so state survives restarts
and is inspectable without a database — matches the existing projects/*/tasks/
folder that was already part of the locked V3 structure.

Receives health signals from agents/monitoring/ai_health_monitor.py (once that's
implemented) to trigger reassignment via task_router when an agent stalls or crashes.
"""
import json
import time
from pathlib import Path

VALID_STATES = {"not_started", "in_progress", "blocked", "in_review", "approved", "shipped"}


class StateManager:
    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def _task_path(self, project: str, task_id: str) -> Path:
        return self.repo_root / "projects" / project / "tasks" / f"{task_id}.json"

    def set_state(self, project: str, task_id: str, state: str, **extra):
        if state not in VALID_STATES:
            raise ValueError(f"'{state}' is not a valid state. Must be one of {VALID_STATES}")

        path = self._task_path(project, task_id)
        path.parent.mkdir(parents=True, exist_ok=True)

        record = {}
        if path.exists():
            record = json.loads(path.read_text())

        record.update({
            "task_id": task_id,
            "project": project,
            "state": state,
            "updated_at": time.time(),
            **extra,
        })
        path.write_text(json.dumps(record, indent=2))
        return record

    def get_state(self, project: str, task_id: str):
        path = self._task_path(project, task_id)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def completed_states(self, project: str) -> set:
        """
        Returns the set of dependency-satisfying flags this project has earned so far
        (e.g. {'requirements_approved', 'database_schema_approved'}), derived from
        which tasks are marked 'shipped' or 'approved'. dependency_manager.can_start()
        checks against this set.
        """
        tasks_dir = self.repo_root / "projects" / project / "tasks"
        if not tasks_dir.is_dir():
            return set()

        flags = set()
        for f in tasks_dir.glob("*.json"):
            record = json.loads(f.read_text())
            if record.get("state") in ("approved", "shipped"):
                flag = record.get("satisfies_flag")
                if isinstance(flag, list):
                    flags.update(flag)
                elif flag:
                    flags.add(flag)
        return flags

    def list_tasks(self, project: str) -> list:
        tasks_dir = self.repo_root / "projects" / project / "tasks"
        if not tasks_dir.is_dir():
            return []
        return [json.loads(f.read_text()) for f in sorted(tasks_dir.glob("*.json"))]
