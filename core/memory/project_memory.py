"""
Project Memory AI

One instance per project (HMIS, School ERP, Hotel PMS, Vendor Hub, ...). Stores
that project's requirements, DB schema notes, API contract references, decisions,
and meeting notes — so agents don't lose context over time.

Distinct from:
  - Engineering Knowledge AI (core/memory/engineering_knowledge.py) — reusable,
    org-wide standards, not project-specific.
  - Memory Manager AI (clients/*/.../conversation_memory.py-style agents) —
    conversation memory for customer-facing product agents, not dev-team context.

Storage: append-only JSONL per category under projects/<project>/memory/<category>.jsonl.
Append-only because decisions and requirements are a history, not a mutable
record — you want to see that a decision changed, not just its current value.
"""
import json
import time
from pathlib import Path

CATEGORIES = ["requirements", "schema", "api_contracts", "decisions", "meeting_notes"]


class ProjectMemory:
    def __init__(self, repo_root, project: str):
        self.repo_root = Path(repo_root)
        self.project = project
        self.memory_dir = self.repo_root / "projects" / project / "memory"
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def _category_path(self, category: str) -> Path:
        if category not in CATEGORIES:
            raise ValueError(f"Unknown memory category '{category}'. Must be one of {CATEGORIES}")
        return self.memory_dir / f"{category}.jsonl"

    def record(self, category: str, content: str, source: str = "unknown", **metadata) -> dict:
        """Append one memory entry. source = which agent/person recorded this (e.g. 'jain-cto-ai', 'founder')."""
        entry = {
            "content": content,
            "source": source,
            "recorded_at": time.time(),
            **metadata,
        }
        path = self._category_path(category)
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")
        return entry

    # Convenience wrappers — read better at call sites than record("requirements", ...)
    def add_requirement(self, content: str, source: str = "unknown", **metadata) -> dict:
        return self.record("requirements", content, source, **metadata)

    def add_schema_note(self, content: str, source: str = "unknown", **metadata) -> dict:
        return self.record("schema", content, source, **metadata)

    def add_api_contract_ref(self, content: str, source: str = "unknown", **metadata) -> dict:
        return self.record("api_contracts", content, source, **metadata)

    def add_decision(self, content: str, source: str = "unknown", **metadata) -> dict:
        return self.record("decisions", content, source, **metadata)

    def add_meeting_note(self, content: str, source: str = "unknown", **metadata) -> dict:
        return self.record("meeting_notes", content, source, **metadata)

    def get(self, category: str) -> list:
        """All entries in one category, oldest first."""
        path = self._category_path(category)
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def get_all(self) -> dict:
        return {category: self.get(category) for category in CATEGORIES}

    def search(self, keyword: str) -> list:
        """
        Simple case-insensitive substring search across every category. No
        embeddings/vector search here deliberately — that's Qdrant's job for
        the GEO/RAG side of the platform, not this. This is meant to be cheap
        and instant for a human or agent skimming project history.
        """
        keyword_lower = keyword.lower()
        results = []
        for category in CATEGORIES:
            for entry in self.get(category):
                if keyword_lower in entry["content"].lower():
                    results.append({**entry, "category": category})
        return sorted(results, key=lambda e: e["recorded_at"])

    def summary(self, max_per_category: int = 5) -> str:
        """
        Compiled, human/agent-readable context block — the thing you'd actually
        inject into an agent's prompt so it doesn't start from zero on every task.
        Most recent entries first within each category.
        """
        lines = [f"# Project Memory — {self.project}"]
        for category in CATEGORIES:
            entries = self.get(category)
            if not entries:
                continue
            lines.append(f"\n## {category.replace('_', ' ').title()} ({len(entries)} total)")
            for entry in entries[-max_per_category:][::-1]:
                lines.append(f"- {entry['content']} (source: {entry['source']})")
        if len(lines) == 1:
            return f"# Project Memory — {self.project}\n(empty — no entries recorded yet)"
        return "\n".join(lines)
