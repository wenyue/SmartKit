"""Read Linux preview paths through directory descriptors, without following links."""

from contextlib import contextmanager
import os
from pathlib import Path
import stat
from typing import Iterator, Sequence, Tuple


def identity(fd: int) -> Tuple[int, int]:
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


@contextmanager
def subdirectory(anchor: int, parts: Sequence[str]) -> Iterator[int]:
    current = os.dup(anchor)
    try:
        for part in parts:
            if part in ("", ".", "..") or "/" in part:
                raise ValueError("Preview path is not confined")
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
            os.close(current)
            current = child
        yield current
    finally:
        os.close(current)


@contextmanager
def directory(path: Path) -> Iterator[int]:
    if not path.is_absolute() or path.anchor != "/":
        raise ValueError("Preview root must be an absolute Linux path")
    anchor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        with subdirectory(anchor, path.parts[1:]) as current:
            yield current
    finally:
        os.close(anchor)


def root_for(path: Path, roots: Sequence[Path]) -> Path:
    if path.anchor != "/" or ".." in path.parts:
        raise ValueError("Preview source must be an absolute, confined Linux path")
    for root in roots:
        if path == root or root in path.parents:
            return root
    raise ValueError("Preview source is outside local_web.preview_roots")


def read_file(parent: int, parts: Sequence[str], limit: int) -> bytes:
    if not parts or parts[-1] in ("", ".", "..") or "/" in parts[-1]:
        raise ValueError("Preview path must name a confined file")
    with subdirectory(parent, parts[:-1]) as folder:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(parts[-1], flags, dir_fd=folder), "rb") as stream:
            info = os.fstat(stream.fileno())
            # A hard link can name content whose other directory entry is outside an approved root.
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError("Preview source must be a single-link regular file within the byte limit")
            result = stream.read(limit + 1)
    if len(result) > limit:
        raise ValueError("Preview source exceeds the byte limit")
    return result


def read_under(root: Path, path: Path, limit: int) -> bytes:
    with directory(root) as anchor:
        return read_file(anchor, path.relative_to(root).parts, limit)
