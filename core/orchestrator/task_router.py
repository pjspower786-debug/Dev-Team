"""
Routes tasks to agents by reading each agent's manifest.json — capabilities,
dependencies, model — rather than a hand-maintained central registry.

Scans agents/**, core/**, and clients/**/manifest.json to build the live Capability
Registry: capability match + lowest queue depth wins the route.

Manifest schema note: `tools` = literal tool/system integrations an agent can call
(git, database, filesystem). `capabilities` = the domain skills routing actually
matches against (laravel, billing, crm, react, etc). These are different things —
don't route off `tools`. Not every agent has `capabilities` filled in yet (most
are still docstring stubs); route() falls back to matching `role` for those, but
that's a coarser match and should be replaced with a real `capabilities` list as
each agent gets implemented. validate_manifests.py warns (not fails) on manifests
missing `capabilities`.

config/agents.yaml is kept only as a thin index (which module path maps to which
agent id) — manifest.json inside each agent folder is authoritative for what that
agent can actually do, what it depends on, and what model/permissions it runs with.
"""
import json
import glob
from pathlib import Path

REGISTRY_GLOBS = ["agents/**/manifest.json", "core/**/manifest.json", "clients/**/manifest.json"]


class NoCapableAgentError(Exception):
    pass


class TaskRouter:
    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def load_registry(self) -> dict:
        registry = {}
        for pattern in REGISTRY_GLOBS:
            for path in glob.glob(str(self.repo_root / pattern), recursive=True):
                with open(path) as f:
                    manifest = json.load(f)
                manifest["_source"] = str(Path(path).relative_to(self.repo_root))
                registry[manifest["id"]] = manifest
        return registry

    def route(self, required_capability: str, registry: dict, queue_depths: dict = None):
        """
        Finds agents whose `capabilities` list contains required_capability
        (falling back to a `role` match for agents that don't have `capabilities`
        filled in yet), then picks the lowest current queue depth.
        queue_depths is {agent_id: int}; agents not present default to 0.

        Raises NoCapableAgentError if nothing in the registry can do this —
        deliberate: silently picking the wrong agent is worse than failing loudly
        so a human notices the capability gap and either builds the agent or
        fixes the manifest.
        """
        queue_depths = queue_depths or {}

        candidates = [
            agent_id for agent_id, manifest in registry.items()
            if required_capability in manifest.get("capabilities", [])
            or (not manifest.get("capabilities") and required_capability.lower() == manifest.get("role", "").lower())
        ]

        if not candidates:
            raise NoCapableAgentError(
                f"No registered agent declares capability '{required_capability}'. "
                f"Check agents/**/manifest.json 'capabilities' fields, or this "
                f"capability genuinely doesn't exist yet."
            )

        candidates.sort(key=lambda aid: queue_depths.get(aid, 0))
        return candidates[0]
