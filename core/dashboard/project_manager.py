"""
Project Manager

Create, edit, delete, import, and export projects. This is the shared logic
behind both scripts/bootstrap_project.py (CLI) and the Admin UI's Projects
tab (admin/app.py) — one implementation, two front ends, so they can't drift
apart.

Safety-conscious on purpose: delete_project() and import_project() both
refuse to act on paths outside projects/<name>/, and delete_project() requires
an explicit confirm=True rather than trusting the caller not to fat-finger a
project name.
"""
import json
import shutil
import zipfile
import io
import time
from pathlib import Path

RESERVED_NAMES = {"", ".", "..", "_base"}


class ProjectError(ValueError):
    pass


def _validate_name(name: str):
    if name in RESERVED_NAMES or "/" in name or "\\" in name or name.startswith("."):
        raise ProjectError(f"'{name}' is not a valid project name.")


def _project_dir(repo_root, name: str) -> Path:
    _validate_name(name)
    return Path(repo_root) / "projects" / name


def list_projects(repo_root) -> list:
    projects_dir = Path(repo_root) / "projects"
    if not projects_dir.is_dir():
        return []
    return sorted(
        p.name for p in projects_dir.iterdir()
        if p.is_dir() and not p.name.startswith("_") and not p.name.startswith(".")
    )


def available_templates(repo_root) -> list:
    templates_dir = Path(repo_root) / "templates" / "project"
    if not templates_dir.is_dir():
        return []
    return sorted(p.name for p in templates_dir.iterdir() if p.is_dir())


def get_project_config(repo_root, name: str) -> dict:
    config_path = _project_dir(repo_root, name) / "config.json"
    if not config_path.is_file():
        raise ProjectError(f"Project '{name}' has no config.json (or doesn't exist).")
    return json.loads(config_path.read_text())


def create_project(repo_root, name: str, template_type: str = "_base") -> dict:
    dest_path = _project_dir(repo_root, name)
    if dest_path.exists():
        raise ProjectError(f"Project '{name}' already exists.")

    template_path = Path(repo_root) / "templates" / "project" / template_type
    if not template_path.is_dir():
        raise ProjectError(
            f"Template '{template_type}' not found. Available: {', '.join(available_templates(repo_root))}"
        )

    shutil.copytree(template_path, dest_path)

    config_path = dest_path / "config.json"
    config = {}
    if config_path.is_file():
        config = json.loads(config_path.read_text())
    config["project_name"] = name
    config["created_from_template"] = f"templates/project/{template_type}"
    config["created_at"] = time.time()
    config_path.write_text(json.dumps(config, indent=2))

    return config


def update_project_config(repo_root, name: str, updates: dict) -> dict:
    """Merges `updates` into config.json — does not require every field, only changes what's given."""
    config_path = _project_dir(repo_root, name) / "config.json"
    if not config_path.is_file():
        raise ProjectError(f"Project '{name}' has no config.json (or doesn't exist).")

    config = json.loads(config_path.read_text())
    config.update(updates)
    config["updated_at"] = time.time()
    config_path.write_text(json.dumps(config, indent=2))
    return config


def delete_project(repo_root, name: str, confirm: bool = False):
    if not confirm:
        raise ProjectError(
            f"Refusing to delete '{name}' without confirm=True. "
            f"Export it first (export_project) if you might want it back."
        )
    project_path = _project_dir(repo_root, name)
    if not project_path.is_dir():
        raise ProjectError(f"Project '{name}' doesn't exist.")
    shutil.rmtree(project_path)


def export_project(repo_root, name: str) -> bytes:
    """Zips projects/<name>/ and returns the raw bytes — caller decides whether
    to write to disk or stream as an HTTP response."""
    project_path = _project_dir(repo_root, name)
    if not project_path.is_dir():
        raise ProjectError(f"Project '{name}' doesn't exist.")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in project_path.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(project_path.parent))
    return buffer.getvalue()


def import_project(repo_root, name: str, zip_bytes: bytes, overwrite: bool = False) -> dict:
    """Imports a zipped project (as produced by export_project) as projects/<name>/.
    Refuses to overwrite an existing project unless overwrite=True."""
    dest_path = _project_dir(repo_root, name)
    if dest_path.exists() and not overwrite:
        raise ProjectError(f"Project '{name}' already exists. Pass overwrite=True to replace it.")
    if dest_path.exists() and overwrite:
        shutil.rmtree(dest_path)

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        # Zip members are expected to be rooted at the original project's folder
        # name (e.g. "hmis/config.json") — extract then normalize to the new name
        # rather than trusting the zip's internal folder name matches `name`.
        names = zf.namelist()
        if not names:
            raise ProjectError("Zip file is empty.")
        top_level = names[0].split("/")[0]

        extract_tmp = dest_path.parent / f".importing_{name}"
        if extract_tmp.exists():
            shutil.rmtree(extract_tmp)
        zf.extractall(extract_tmp)

        source = extract_tmp / top_level
        if not source.is_dir():
            shutil.rmtree(extract_tmp)
            raise ProjectError("Zip file doesn't look like a project export (no top-level folder found).")

        shutil.move(str(source), str(dest_path))
        shutil.rmtree(extract_tmp)

    config_path = dest_path / "config.json"
    config = {}
    if config_path.is_file():
        config = json.loads(config_path.read_text())
    config["project_name"] = name
    config["imported_at"] = time.time()
    config_path.write_text(json.dumps(config, indent=2))
    return config
