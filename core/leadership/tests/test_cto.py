"""Tests for the CTO AI engine — chat, spec compilation, and the per-project instance loader."""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from core.leadership.cto import CTOEngine, load_cto_for_project
from core.memory.project_memory import ProjectMemory


class FakeProvider:
    def __init__(self, response="Fake reply"):
        self.response = response
        self.calls = []

    def generate(self, prompt, system=None, max_tokens=4096):
        self.calls.append({"prompt": prompt, "system": system})
        return self.response


def test_chat_records_both_sides_of_the_exchange(tmp_path):
    engine = CTOEngine(tmp_path, name="Jain", provider=FakeProvider("Sounds good, a few questions..."))
    reply = engine.chat("hmis", "I want a patient check-in screen")

    assert reply == "Sounds good, a few questions..."
    notes = ProjectMemory(tmp_path, "hmis").get("meeting_notes")
    assert len(notes) == 2
    assert notes[0]["role"] == "user"
    assert notes[0]["content"] == "I want a patient check-in screen"
    assert notes[1]["role"] == "assistant"
    assert notes[1]["source"] == "jain"


def test_chat_includes_prior_history_in_the_next_prompt(tmp_path):
    fake = FakeProvider("first-reply-unique-marker")
    engine = CTOEngine(tmp_path, name="Jain", provider=fake)

    engine.chat("hmis", "first message")
    fake.response = "second-reply-unique-marker"
    engine.chat("hmis", "second message")

    second_prompt = fake.calls[1]["prompt"]
    assert "first message" in second_prompt
    assert "first-reply-unique-marker" in second_prompt  # prior exchange is real context
    assert "second-reply-unique-marker" not in second_prompt  # doesn't exist yet when this prompt was built


def test_chat_includes_project_memory_context(tmp_path):
    memory = ProjectMemory(tmp_path, "hmis")
    memory.add_requirement("Must support DPDPA consent flows")

    fake = FakeProvider()
    engine = CTOEngine(tmp_path, provider=fake)
    engine.chat("hmis", "let's talk about the patient screen")

    assert "DPDPA" in fake.calls[0]["prompt"]


def test_compile_spec_fails_with_no_conversation(tmp_path):
    engine = CTOEngine(tmp_path, provider=FakeProvider())
    with pytest.raises(RuntimeError, match="No chat history"):
        engine.compile_spec("hmis")


def test_compile_spec_writes_markdown_and_records_requirement(tmp_path):
    fake = FakeProvider()
    engine = CTOEngine(tmp_path, name="Jain", provider=fake)
    engine.chat("hmis", "we need a patient check-in screen")

    fake.response = "# Spec\n\n## Overview\nPatient check-in..."
    result = engine.compile_spec("hmis", task_id="spec-test-1")

    spec_path = Path(result["spec_path"])
    assert spec_path.is_file()
    assert spec_path.read_text() == "# Spec\n\n## Overview\nPatient check-in..."

    requirements = ProjectMemory(tmp_path, "hmis").get("requirements")
    assert any("spec-test-1" in r["content"] for r in requirements)


def test_load_cto_for_project_resolves_jain_for_hmis(tmp_path):
    """Uses the real repo's clients/ directory (not a temp copy) since that's
    what actually needs to resolve correctly — Jain's manifest and prompt are
    real platform data, not test fixtures."""
    import shutil
    shutil.copytree(REPO_ROOT / "clients", tmp_path / "clients")
    (tmp_path / "projects" / "hmis").mkdir(parents=True)
    (tmp_path / "projects" / "hmis" / "config.json").write_text('{"cto_instance": "jain-cto-ai"}')

    engine = load_cto_for_project(tmp_path, "hmis", provider=FakeProvider())
    assert engine.name == "Jain"
    assert "Jain" in engine.system_prompt


def test_load_cto_for_project_falls_back_to_generic_when_unset(tmp_path):
    (tmp_path / "projects" / "unnamed_project").mkdir(parents=True)
    (tmp_path / "projects" / "unnamed_project" / "config.json").write_text('{}')

    engine = load_cto_for_project(tmp_path, "unnamed_project", provider=FakeProvider())
    assert engine.name == "CTO AI"


def test_load_cto_for_project_raises_on_unknown_instance(tmp_path):
    (tmp_path / "clients").mkdir()
    (tmp_path / "projects" / "x").mkdir(parents=True)
    (tmp_path / "projects" / "x" / "config.json").write_text('{"cto_instance": "nonexistent-ai"}')

    with pytest.raises(ValueError, match="nonexistent-ai"):
        load_cto_for_project(tmp_path, "x", provider=FakeProvider())
