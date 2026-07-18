"""Tests for Project Manager — create/edit/delete/import/export, run against a temp repo copy."""
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from core.dashboard.project_manager import (
    create_project, update_project_config, delete_project,
    export_project, import_project, list_projects, get_project_config,
    available_templates, ProjectError,
)


@pytest.fixture
def repo(tmp_path):
    """Only what project_manager actually needs: a templates/ dir, mirroring the real repo."""
    shutil.copytree(REPO_ROOT / "templates", tmp_path / "templates")
    (tmp_path / "projects").mkdir()
    return tmp_path


def test_create_project_from_template(repo):
    config = create_project(repo, "new_hospital", template_type="hmis")
    assert config["project_name"] == "new_hospital"
    assert (repo / "projects" / "new_hospital" / "config.json").is_file()
    assert (repo / "projects" / "new_hospital" / "memory").is_dir()


def test_create_project_refuses_to_overwrite_existing(repo):
    create_project(repo, "dup", template_type="_base")
    with pytest.raises(ProjectError, match="already exists"):
        create_project(repo, "dup", template_type="_base")


def test_create_project_rejects_unknown_template(repo):
    with pytest.raises(ProjectError, match="not found"):
        create_project(repo, "x", template_type="nonexistent_template")


def test_create_project_rejects_unsafe_names(repo):
    for bad_name in ["../escape", "a/b", "_base", ".hidden"]:
        with pytest.raises(ProjectError):
            create_project(repo, bad_name)


def test_update_project_config_merges_not_replaces(repo):
    create_project(repo, "proj", template_type="_base")
    update_project_config(repo, "proj", {"description": "Updated description"})
    config = get_project_config(repo, "proj")
    assert config["description"] == "Updated description"
    assert config["project_name"] == "proj"  # untouched fields survive


def test_delete_project_requires_explicit_confirm(repo):
    create_project(repo, "temp_proj", template_type="_base")
    with pytest.raises(ProjectError, match="confirm"):
        delete_project(repo, "temp_proj")
    assert (repo / "projects" / "temp_proj").exists()  # not deleted


def test_delete_project_with_confirm_actually_deletes(repo):
    create_project(repo, "temp_proj2", template_type="_base")
    delete_project(repo, "temp_proj2", confirm=True)
    assert not (repo / "projects" / "temp_proj2").exists()


def test_export_then_import_roundtrip(repo):
    create_project(repo, "original", template_type="hmis")
    update_project_config(repo, "original", {"description": "has real content"})

    zip_bytes = export_project(repo, "original")
    assert len(zip_bytes) > 0

    imported_config = import_project(repo, "restored", zip_bytes)
    assert imported_config["project_name"] == "restored"
    assert imported_config["description"] == "has real content"
    assert (repo / "projects" / "restored" / "config.json").is_file()


def test_import_refuses_to_overwrite_without_flag(repo):
    create_project(repo, "existing", template_type="_base")
    zip_bytes = export_project(repo, "existing")
    with pytest.raises(ProjectError, match="already exists"):
        import_project(repo, "existing", zip_bytes)


def test_import_overwrites_when_flag_set(repo):
    create_project(repo, "existing2", template_type="_base")
    zip_bytes = export_project(repo, "existing2")
    result = import_project(repo, "existing2", zip_bytes, overwrite=True)
    assert result["project_name"] == "existing2"


def test_list_projects_excludes_underscore_and_dot_dirs(repo):
    create_project(repo, "visible", template_type="_base")
    (repo / "projects" / "_hidden").mkdir()
    (repo / "projects" / ".alsohidden").mkdir()
    assert list_projects(repo) == ["visible"]


def test_available_templates_lists_real_templates(repo):
    templates = available_templates(repo)
    assert "hmis" in templates
    assert "_base" in templates
