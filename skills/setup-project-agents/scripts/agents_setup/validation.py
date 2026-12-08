from __future__ import annotations

import re
from pathlib import PurePosixPath

from .renderer import RenderError, RenderedState
from project_config.structured import format_for_path
from project_state.paths import is_project_mirror
from project_state.structured import parse_document


_REFERENCE = re.compile(r'(?:Apply @|Follow `)(\.agents/[^`\s]+)')
def validate_rendered_state(rendered: RenderedState) -> None:
    """Validate staged native configs and wrapper references without touching the host."""
    files = rendered.files_by_path
    preserved = {path.as_posix() for path in rendered.preserved_paths}
    for path, content in files.items():
        relative = PurePosixPath(path)
        format_name = format_for_path(relative)
        if format_name is not None:
            parse_document(content, format_name)
        # Project host settings are validated above. Only generated wrappers own prompt references.
        if path == '.codex/config.toml':
            continue
        # Complete native documents retain project-owned prompt references, unlike generated wrappers.
        if relative not in rendered.native_agent_paths and path.endswith(('.md', '.mdc', '.toml')):
            text = content.decode()
            if is_project_mirror(relative):
                continue
            for reference in _REFERENCE.findall(text):
                if reference not in files and reference not in preserved:
                    raise RenderError(f'wrapper reference is not rendered: {reference}')
