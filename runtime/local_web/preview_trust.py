"""Resolve preview permissions from the issuing Harness's user settings."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Dict, Iterator, Mapping, Optional, Sequence, Tuple

from project_state.models import Harness
from project_state.structured import parse_document

from . import artifacts, preview_paths


_CONFIG = {
    Harness.CODEX: ("CODEX_HOME", ".codex", "config.toml"),
    Harness.COPILOT: ("COPILOT_HOME", ".copilot", "config.json"),
    Harness.QODER: ("QODER_CONFIG_DIR", ".qoder", "settings.json"),
}


def _project_entries(harness: Harness, document: Mapping[str, object]) -> Iterator[Tuple[str, bool]]:
    if harness == Harness.CODEX:
        projects = document.get("projects")
        if isinstance(projects, dict):
            for name, project in projects.items():
                level = project.get("trust_level") if isinstance(project, dict) else None
                if level in ("trusted", "untrusted"):
                    yield name, level == "trusted"
        return

    if harness == Harness.COPILOT:
        folders = document.get("trustedFolders")
    else:
        permissions = document.get("permissions")
        folders = permissions.get("trustDirectories") if isinstance(permissions, dict) else None
    if isinstance(folders, list):
        for folder in folders:
            if isinstance(folder, str):
                yield folder, True


@dataclass(frozen=True)
class PreviewAccess:
    """One issuing Harness's user-level grants and the owner's extra roots."""

    roots: Sequence[Path]
    harness: Optional[Harness]
    config_path: Optional[Path]
    projects: Mapping[Path, bool]

    def root_for(self, path: Path, *, files: Sequence[str] = (), anchor: Optional[Path] = None) -> Path:
        if path.anchor != "/" or ".." in path.parts:
            raise ValueError("Preview source must be an absolute, confined Linux path")
        ancestors = (path, *path.parents)
        # Explicit refusals apply before any grant, including both sides of a rename.
        if (any(self.projects.get(parent) is False for parent in ancestors)
                or any(self.projects.get(parent) is False for name in files for parent in (path / name).parents)):
            raise ValueError("Preview source is in an untrusted project")

        # Live links keep their original anchor when another root is added.
        candidates = [parent for parent in ancestors if anchor is None or parent == anchor]
        grant = next((root for root in self.roots if root in candidates), None)
        if grant is None:
            grant = next((root for root in candidates if self.projects.get(root)), None)

        # Check inherited refusals even when an explicit root already covers the worktree.
        if self.projects and (grant is None or False in self.projects.values()):
            for checkout in ancestors:
                if checkout == checkout.parent:
                    continue
                project = _registered_project(checkout, self.projects)
                if project is None:
                    continue
                if any(self.projects.get(p) is False for p in (project, *project.parents)):
                    raise ValueError("The worktree belongs to an untrusted project")
                if grant is None and checkout in candidates:
                    grant = checkout
        if grant is not None:
            return grant
        raise ValueError("Preview source is outside local_web.preview_roots and trusted projects")


def access(roots: Sequence[Path], harness: Optional[Harness]) -> PreviewAccess:
    if harness is None or harness == Harness.CURSOR:
        return PreviewAccess(roots, harness, None, {})
    variable, default, filename = _CONFIG[harness]
    home = Path(os.environ.get(variable) or Path.home() / default)
    if not home.is_absolute():
        raise ValueError(f"{variable} must be an absolute user configuration directory")
    path = home / filename
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return PreviewAccess(roots, harness, path, {})
    except OSError:
        raise ValueError(f"Cannot read {harness.value} user configuration") from None
    try:
        if harness == Harness.CODEX:
            document = parse_document(content, "toml")
        else:
            document = json.loads(content.decode("utf-8"), object_pairs_hook=artifacts._unique_object)
            if not isinstance(document, dict):
                raise ValueError("Expected a settings object")
    except (ValueError, RecursionError):
        # Parser errors can include private settings. A malformed file may hide a refusal.
        raise ValueError(f"Invalid {harness.value} user configuration") from None

    projects: Dict[Path, bool] = {}
    for name, trusted in _project_entries(harness, document):
        root = Path(name)
        if root.anchor != "/" or root == root.parent or ".." in root.parts or "\x00" in name:
            continue
        projects[root] = trusted and projects.get(root, True)
    return PreviewAccess(roots, harness, path, projects)


def _git_path(directory: Path, value: bytes) -> Path:
    # Git can store absolute or relative paths in either direction.
    return Path(os.path.abspath(directory / os.fsdecode(value.rstrip(b"\r\n"))))


def _registered_project(checkout: Path, projects: Mapping[Path, bool]) -> Optional[Path]:
    # Check both directions of Git's registration without running Git on a web request.
    # A copied .git pointer by itself does not establish membership.
    try:
        pointer = preview_paths.read_under(checkout, checkout / ".git", 8192)
        if not pointer.startswith(b"gitdir: "):
            return None
        admin = _git_path(checkout, pointer[len(b"gitdir: "):])
        common = admin.parent.parent
        project = common.parent
        if admin.parent.name != "worktrees" or common.name != ".git":
            return None
        if not any(parent in projects for parent in (project, *project.parents)):
            return None
        backlink = preview_paths.read_under(project, admin / "gitdir", 8192)
        shared = preview_paths.read_under(project, admin / "commondir", 8192)
        if _git_path(admin, backlink) == checkout / ".git" and _git_path(admin, shared) == common:
            return project
        return None
    except (OSError, ValueError):
        # Missing, unreadable or unconfined metadata cannot establish inherited trust.
        return None
