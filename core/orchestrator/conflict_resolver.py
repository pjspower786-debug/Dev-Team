"""
Packages conflicting agent outputs with tradeoffs and routes to CTO AI
(the project's cto_instance, e.g. Jain), or to the Human Approval Gate if the
conflict touches money, PII, or production data. Logs the resolution both to
projects/<project>/logs/conflicts.jsonl (raw event log) and to Project Memory AI's
"decisions" category (the durable, agent-readable record) so the same tradeoff
isn't re-litigated on the next feature.
"""
import json
import time
from pathlib import Path


class ConflictResolver:
    def __init__(self, repo_root: Path, project_memory_factory=None):
        self.repo_root = Path(repo_root)
        # Injected rather than imported directly, to avoid a core/orchestrator <-> core/memory
        # circular import — Orchestrator passes its memory() accessor in.
        self._project_memory_factory = project_memory_factory

    def _log_path(self, project: str) -> Path:
        return self.repo_root / "projects" / project / "logs" / "conflicts.jsonl"

    def resolve(self, project: str, task_id: str, positions: list, high_stakes: bool = False):
        """
        positions: list of {"agent_id": str, "position": str, "tradeoffs": str}
        high_stakes: True if this touches money, PII, or production data —
        routes to the Human Approval Gate instead of CTO AI.

        Returns the routing decision; does not make the call itself (CTO AI /
        a human still decides) — this just packages and records it.
        """
        route_to = "human_approval_gate" if high_stakes else "cto_ai"

        record = {
            "task_id": task_id,
            "project": project,
            "positions": positions,
            "routed_to": route_to,
            "logged_at": time.time(),
            "resolution": None,  # filled in once CTO AI / human decides
        }

        path = self._log_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(record) + "\n")

        if self._project_memory_factory:
            positions_summary = "; ".join(f"{p['agent_id']}: {p['position']}" for p in positions)
            self._project_memory_factory(project).add_decision(
                f"Conflict on task '{task_id}' routed to {route_to}. Positions: {positions_summary}",
                source="conflict_resolver",
                task_id=task_id,
            )

        return record
