"""Tests for Project Memory AI — storage, categories, search, and summary."""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from core.memory.project_memory import ProjectMemory, CATEGORIES


@pytest.fixture
def memory(tmp_path):
    return ProjectMemory(tmp_path, "test_project")


def test_record_persists_and_reads_back(memory):
    memory.add_requirement("Users must be able to reset their password", source="founder")
    entries = memory.get("requirements")
    assert len(entries) == 1
    assert entries[0]["content"] == "Users must be able to reset their password"
    assert entries[0]["source"] == "founder"


def test_entries_are_append_only_not_overwritten(memory):
    memory.add_decision("Use MySQL for HMIS", source="jain-cto-ai")
    memory.add_decision("Reconsidered — still MySQL, but with read replicas", source="jain-cto-ai")
    decisions = memory.get("decisions")
    assert len(decisions) == 2
    assert "read replicas" in decisions[-1]["content"]


def test_unknown_category_raises(memory):
    with pytest.raises(ValueError):
        memory.record("nonsense_category", "should fail")


def test_search_finds_across_categories(memory):
    memory.add_requirement("Support DPDPA consent flows", source="founder")
    memory.add_decision("DPDPA consent handled via a dedicated middleware", source="jain-cto-ai")
    memory.add_schema_note("Unrelated: patients table needs an index", source="database-architect-ai")

    results = memory.search("dpdpa")
    assert len(results) == 2
    categories_found = {r["category"] for r in results}
    assert categories_found == {"requirements", "decisions"}


def test_search_is_case_insensitive(memory):
    memory.add_requirement("Support WhatsApp notifications", source="founder")
    assert len(memory.search("whatsapp")) == 1
    assert len(memory.search("WHATSAPP")) == 1


def test_get_all_returns_every_category(memory):
    memory.add_requirement("req 1")
    all_entries = memory.get_all()
    assert set(all_entries.keys()) == set(CATEGORIES)
    assert len(all_entries["requirements"]) == 1
    assert all_entries["decisions"] == []


def test_summary_on_empty_project(memory):
    summary = memory.summary()
    assert "empty" in summary.lower()


def test_summary_includes_recorded_entries(memory):
    memory.add_requirement("Support multi-tenant schools", source="founder")
    memory.add_decision("Use Laravel Global Scopes for tenant isolation", source="jain-cto-ai")
    summary = memory.summary()
    assert "multi-tenant schools" in summary
    assert "Global Scopes" in summary
    assert "Requirements" in summary
    assert "Decisions" in summary


def test_two_projects_have_isolated_memory(tmp_path):
    mem_a = ProjectMemory(tmp_path, "project_a")
    mem_b = ProjectMemory(tmp_path, "project_b")
    mem_a.add_requirement("Only in project A")
    assert mem_a.get("requirements")
    assert not mem_b.get("requirements")
