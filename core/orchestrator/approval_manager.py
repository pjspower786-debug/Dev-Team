"""
Human Approval Gate. Blocks progression on tasks whose type matches
config/app.yaml -> orchestrator.human_approval_required_for, until a human
explicitly approves.

Pending approvals are written to projects/<project>/approvals/<task_id>.json —
that folder already existed in the locked V3 structure for exactly this. A human
(or, later, the V4 dashboard) approves by flipping "status" to "approved" in that
file, or via approve()/reject() below.
"""
import json
import time
from pathlib import Path

import yaml


class ApprovalManager:
    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)
        config = yaml.safe_load((self.repo_root / "config" / "app.yaml").read_text())
        self.gated_task_types = set(config["orchestrator"]["human_approval_required_for"])

    def requires_approval(self, task_type: str) -> bool:
        return task_type in self.gated_task_types

    def _approval_path(self, project: str, task_id: str) -> Path:
        return self.repo_root / "projects" / project / "approvals" / f"{task_id}.json"

    def request_approval(self, project: str, task_id: str, task_type: str, summary: str):
        path = self._approval_path(project, task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "task_id": task_id,
            "project": project,
            "task_type": task_type,
            "summary": summary,
            "status": "pending",
            "requested_at": time.time(),
            "decided_at": None,
            "decided_by": None,
        }
        path.write_text(json.dumps(record, indent=2))
        return record

    def get_status(self, project: str, task_id: str):
        path = self._approval_path(project, task_id)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def approve(self, project: str, task_id: str, decided_by: str):
        return self._decide(project, task_id, "approved", decided_by)

    def reject(self, project: str, task_id: str, decided_by: str, reason: str = ""):
        return self._decide(project, task_id, "rejected", decided_by, reason=reason)

    def _decide(self, project: str, task_id: str, status: str, decided_by: str, reason: str = ""):
        path = self._approval_path(project, task_id)
        if not path.exists():
            raise FileNotFoundError(f"No pending approval found for {project}/{task_id}")
        record = json.loads(path.read_text())
        record.update({
            "status": status,
            "decided_at": time.time(),
            "decided_by": decided_by,
            "reason": reason,
        })
        path.write_text(json.dumps(record, indent=2))
        return record
