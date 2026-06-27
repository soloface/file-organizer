"""Directory scanner — collects file metadata for the organizer.

Responsibilities (per spec §5.1):
  * Walk a directory (recursive or flat), collecting FileInfo for regular files.
  * Skip directories, symlinks (to avoid cycles), and excluded patterns.
  * Never abort on a single error — collect errors into ScanResult.errors.

The scanner only reads metadata; it does not modify the filesystem.
"""

import os
from dataclasses import dataclass, field
from fnmatch import fnmatch
from typing import List, Optional


@dataclass
class FileInfo:
    """Metadata for a single regular file."""

    path: str        # absolute path
    name: str        # base filename
    ext: str         # lowercase extension, including the leading dot (e.g. ".jpg")
    size: int        # size in bytes
    mtime: float     # modification timestamp (epoch seconds)
    is_hidden: bool  # whether the name begins with "."


@dataclass
class ScanError:
    """A path that could not be scanned, with the reason."""

    path: str
    reason: str


@dataclass
class ScanResult:
    """Outcome of a scan: collected files plus any per-path errors."""

    files: List[FileInfo] = field(default_factory=list)
    errors: List[ScanError] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.files)


def _is_hidden_name(name: str) -> bool:
    return name.startswith(".") and name not in (".", "..")


class Scanner:
    """Walks a root directory and emits FileInfo records.

    Args:
        root_path:      Directory to scan.
        recursive:      Descend into subdirectories.
        include_hidden: Include files (and dirs, when recursive) whose name
                        starts with ".".
        exclude:        fnmatch patterns matched against the filename, and/or
                        bare extensions (".jpg" or "jpg").
    """

    def __init__(
        self,
        root_path: str,
        recursive: bool = False,
        include_hidden: bool = False,
        exclude: Optional[List[str]] = None,
    ) -> None:
        self.root_path = os.path.abspath(root_path)
        self.recursive = recursive
        self.include_hidden = include_hidden
        self.exclude = [p for p in (exclude or []) if p]

    def scan(self) -> ScanResult:
        """Scan the root directory and return collected files and errors.

        Uses an explicit stack (os.scandir) rather than recursion so very deep
        trees (spec §8.2: depth 100) cannot overflow the interpreter stack.
        """
        result = ScanResult()
        stack = [self.root_path]

        while stack:
            current = stack.pop()
            try:
                entries = list(os.scandir(current))
            except OSError as exc:
                result.errors.append(ScanError(current, str(exc)))
                continue

            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue  # never follow links — avoids cycles
                    if entry.is_dir(follow_symlinks=False):
                        if self.recursive and (
                            self.include_hidden or not _is_hidden_name(entry.name)
                        ):
                            stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue

                    name = entry.name
                    hidden = _is_hidden_name(name)
                    if hidden and not self.include_hidden:
                        continue
                    if self._is_excluded(name):
                        continue

                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError as exc:
                        result.errors.append(ScanError(entry.path, str(exc)))
                        continue

                    result.files.append(
                        FileInfo(
                            path=entry.path,
                            name=name,
                            ext=_ext_of(name),
                            size=st.st_size,
                            mtime=st.st_mtime,
                            is_hidden=hidden,
                        )
                    )
                except OSError as exc:
                    result.errors.append(ScanError(entry.path, str(exc)))

        return result

    def _is_excluded(self, name: str) -> bool:
        if not self.exclude:
            return False
        ext = _ext_of(name)
        lowered = name.lower()
        for pat in self.exclude:
            pl = pat.lower()
            # filename match (case-insensitive fnmatch)
            if fnmatch(lowered, pl):
                return True
            # extension match: ".jpg" or "jpg"
            if pl.startswith("."):
                if ext == pl:
                    return True
            elif ext == "." + pl:
                return True
        return False


def _ext_of(name: str) -> str:
    """Lowercase extension including the leading dot; "" for none."""
    _, ext = os.path.splitext(name)
    return ext.lower()
