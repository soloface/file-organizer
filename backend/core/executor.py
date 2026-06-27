"""Executor — performs (or simulates) the file moves.

Per spec §5.3:
  * Conflict strategies: rename (foo.txt → foo_1.txt …), skip, overwrite.
  * Dry-run never touches the filesystem; it prints the planned move.
  * Each file move is independent — one failure does not abort the rest.

To make dry-run conflict predictions accurate, planned destinations are
tracked in-memory (otherwise a second file aimed at the same target would not
see the first, since nothing was actually written).
"""

import os
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Set, TextIO

from .classifier import ClassificationResult


@dataclass
class MoveRecord:
    file: str        # filename at the destination (renamed if applicable)
    from_dir: str    # source directory
    to_dir: str      # target sub-directory name
    status: str      # moved | would_move | skipped | error
    reason: str = ""


@dataclass
class ErrorRecord:
    file: str
    reason: str


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class OperationReport:
    directory: str
    dry_run: bool
    details: List[MoveRecord] = field(default_factory=list)
    errors: List[ErrorRecord] = field(default_factory=list)
    timestamp: str = field(default_factory=_utc_timestamp)

    def summary(self) -> dict:
        moved = sum(1 for d in self.details if d.status == "moved")
        would = sum(1 for d in self.details if d.status == "would_move")
        skipped = sum(1 for d in self.details if d.status == "skipped")
        return {
            "total_files": len(self.details),
            "moved": moved,
            "would_move": would,
            "skipped": skipped,
            "errors": len(self.errors),
        }

    def categories(self) -> dict:
        cats: dict = {}
        for d in self.details:
            if d.status in ("moved", "would_move"):
                cats[d.to_dir] = cats.get(d.to_dir, 0) + 1
        return cats


class Executor:
    def __init__(
        self,
        root_path: str,
        dry_run: bool = False,
        conflict_strategy: str = "rename",
        cleanup_empty_dirs: bool = True,
        verbose: bool = False,
        quiet: bool = False,
        out: TextIO = None,
    ) -> None:
        self.root = os.path.abspath(root_path)
        self.dry_run = dry_run
        self.conflict_strategy = conflict_strategy
        self.cleanup_empty_dirs = cleanup_empty_dirs
        self.verbose = verbose
        self.quiet = quiet
        self.out = out if out is not None else sys.stdout
        # destinations that will exist after this run (for accurate conflicts)
        self._planned: Set[str] = set()

    def execute(
        self, classifications: List[ClassificationResult]
    ) -> OperationReport:
        report = OperationReport(directory=self.root, dry_run=self.dry_run)
        for c in classifications:
            if c.action != "move":
                report.details.append(
                    MoveRecord(
                        file=c.file.name,
                        from_dir=os.path.dirname(c.file.path),
                        to_dir=c.target_dir,
                        status="skipped",
                        reason=c.reason or "skipped",
                    )
                )
                continue
            self._process(c, report)

        if not self.dry_run and self.cleanup_empty_dirs:
            self._cleanup_empty_dirs()
        return report

    # ------------------------------------------------------------------ #
    def _process(self, c: ClassificationResult, report: OperationReport) -> None:
        src = c.file.path
        target_dir_abs = os.path.join(self.root, c.target_dir)
        filename = c.file.name
        from_dir = os.path.dirname(src)

        dst, resolution = self._resolve_destination(target_dir_abs, filename)

        if dst is None or resolution == "skip":
            rec = MoveRecord(
                file=filename,
                from_dir=from_dir,
                to_dir=c.target_dir,
                status="skipped",
                reason="destination exists (skip)",
            )
            report.details.append(rec)
            self._log_skip(rec)
            return

        if self.dry_run:
            self._planned.add(dst)
            rec = MoveRecord(
                file=os.path.basename(dst),
                from_dir=from_dir,
                to_dir=c.target_dir,
                status="would_move",
                reason=resolution or "",
            )
            report.details.append(rec)
            self._log_dry_run(src, dst)
            return

        # real run
        try:
            os.makedirs(target_dir_abs, exist_ok=True)
        except OSError as exc:
            err = f"cannot create target dir {c.target_dir}: {exc}"
            report.errors.append(ErrorRecord(filename, err))
            report.details.append(
                MoveRecord(
                    file=filename, from_dir=from_dir, to_dir=c.target_dir,
                    status="error", reason=err,
                )
            )
            return

        try:
            shutil.move(src, dst)
            self._planned.add(dst)
            rec = MoveRecord(
                file=os.path.basename(dst),
                from_dir=from_dir,
                to_dir=c.target_dir,
                status="moved",
                reason=resolution or "",
            )
            report.details.append(rec)
            self._log_move(src, dst)
        except OSError as exc:
            report.errors.append(ErrorRecord(filename, str(exc)))
            report.details.append(
                MoveRecord(
                    file=filename, from_dir=from_dir, to_dir=c.target_dir,
                    status="error", reason=str(exc),
                )
            )

    def _conflict(self, path: str) -> bool:
        return path in self._planned or os.path.exists(path)

    def _resolve_destination(
        self, target_dir_abs: str, filename: str
    ):
        """Return (abs_destination_path, resolution).

        resolution is "" (no conflict), "rename", "overwrite", or "skip".
        dst is None only when the file is skipped.
        """
        dst = os.path.join(target_dir_abs, filename)
        if not self._conflict(dst):
            return dst, ""

        if self.conflict_strategy == "overwrite":
            return dst, "overwrite"
        if self.conflict_strategy == "skip":
            return None, "skip"
        # rename (default): foo.txt → foo_1.txt, foo_2.txt …
        base, ext = os.path.splitext(filename)
        for i in range(1, 100_001):
            candidate = os.path.join(target_dir_abs, f"{base}_{i}{ext}")
            if not self._conflict(candidate):
                return candidate, "rename"
        return None, "skip"  # exhausted — give up safely

    # ------------------------------------------------------------------ #
    def _cleanup_empty_dirs(self) -> None:
        """Remove now-empty subdirectories under root (never root itself)."""
        for dirpath, _dirnames, _filenames in os.walk(self.root, topdown=False):
            if os.path.abspath(dirpath) == self.root:
                continue
            try:
                if not os.listdir(dirpath):
                    os.rmdir(dirpath)
            except OSError:
                pass  # non-empty or no permission — leave it

    # ------------------------------------------------------------------ #
    def _log_dry_run(self, src: str, dst: str) -> None:
        if self.quiet:
            return
        print(f"[DRY-RUN] Would move: {src} → {dst}", file=self.out)

    def _log_move(self, src: str, dst: str) -> None:
        if self.quiet or not self.verbose:
            return
        print(f"Moved: {src} → {dst}", file=self.out)

    def _log_skip(self, rec: MoveRecord) -> None:
        if self.quiet or not self.verbose:
            return
        print(f"Skipped: {rec.file} ({rec.reason})", file=self.out)
