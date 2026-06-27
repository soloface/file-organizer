"""Render an :class:`OperationReport` as a clean, colored terminal summary.

This is the human-facing output of the CLI (distinct from the machine-readable
JSON/Markdown report the backend ``Reporter`` writes to a file). The function
returns a single string; ``organize.py`` prints it. All color goes through the
caller-supplied :class:`Colorizer`, so the same code renders colored on a TTY
and plain when color is disabled / piped.
"""

import os
from typing import List, Optional

from .colors import Colorizer

# How many per-file detail / error lines to print before switching to a
# "… and N more" note, to protect the terminal from a 100k-file flood.
_DETAIL_CAP = 200
_ERROR_CAP = 25


def _shorten_path(path: str) -> str:
    """Replace the home directory prefix with ``~`` for display."""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if home and path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def _format_elapsed(elapsed: Optional[float]) -> str:
    if elapsed is None:
        return ""
    if elapsed < 60:
        return f"{elapsed:0.1f}s"
    minutes = int(elapsed // 60)
    seconds = int(elapsed - minutes * 60)
    return f"{minutes}m{seconds:0{2}}s"


def format_summary(
    report,
    colorizer: Colorizer,
    *,
    directory: Optional[str] = None,
    elapsed: Optional[float] = None,
    verbose: bool = False,
) -> str:
    """Build the colored summary string for *report*.

    Args:
        report:    backend ``OperationReport``.
        colorizer: active :class:`Colorizer`.
        directory: display path (defaults to ``report.directory``).
        elapsed:   wall-clock seconds for the run (optional).
        verbose:   when True, append a per-file detail section.
    """
    c = colorizer
    s = report.summary()
    cats = report.categories()
    dry_run = report.dry_run
    display_dir = _shorten_path(directory or report.directory)

    lines: List[str] = []

    # --- header line --------------------------------------------------------
    moved_or_would = s["would_move"] if dry_run else s["moved"]
    verb = "would move" if dry_run else "moved"
    elapsed_str = _format_elapsed(elapsed)
    tail = f" ({c.dim(elapsed_str)})" if elapsed_str else ""

    if dry_run:
        icon = c.cyan("◇")
        head = (
            f"{icon} Dry run — {c.bold(str(moved_or_would))} of "
            f"{c.bold(str(s['total_files']))} files {verb}"
        )
    elif s["errors"]:
        icon = c.yellow("✓")
        head = (
            f"{icon} Organized {c.bold(str(s['total_files']))} files — "
            f"{c.green(str(s['moved']))} {verb}, "
            f"{c.yellow(str(s['skipped']))} skipped, "
            f"{c.red(str(s['errors']))} errored"
        )
    else:
        icon = c.green("✓")
        skipped_part = f", {c.yellow(str(s['skipped']))} skipped" if s["skipped"] else ""
        head = (
            f"{icon} Organized {c.bold(str(s['total_files']))} files — "
            f"{c.green(str(s['moved']))} {verb}{skipped_part}"
        )

    where = f" in {c.dim(display_dir)}" if display_dir else ""
    lines.append(f"{head}{where}{tail}")

    if dry_run:
        lines.append(c.dim("  No files were moved."))

    # --- summary counts -----------------------------------------------------
    count_rows = []
    if dry_run:
        count_rows.append(("would move", s["would_move"], c.cyan))
    else:
        count_rows.append(("moved", s["moved"], c.green))
    count_rows.append(("skipped", s["skipped"], c.yellow if s["skipped"] else c.gray))
    if s["errors"]:
        count_rows.append(("errors", s["errors"], c.red))

    label_width = max(len(label) for label, _, _ in count_rows)
    for label, value, color in count_rows:
        lines.append(f"    {color(label):<{label_width}}  {c.bold(str(value)):>6}")

    # --- category breakdown -------------------------------------------------
    if cats:
        lines.append("")
        lines.append(f"  {c.bold('By category')}")
        ordered = sorted(cats.items(), key=lambda kv: (-kv[1], kv[0]))
        cat_label_w = max(len(name) for name, _ in ordered)
        for name, count in ordered:
            lines.append(
                f"    {c.cyan(name):<{cat_label_w}}  {c.bold(str(count)):>6}"
            )

    # --- errors -------------------------------------------------------------
    if report.errors:
        lines.append("")
        lines.append(f"  {c.bold(c.red('Errors'))}")
        shown = report.errors[:_ERROR_CAP]
        for err in shown:
            lines.append(f"    {c.red('✗')} {err.file} {c.dim('—')} {err.reason}")
        rest = len(report.errors) - len(shown)
        if rest > 0:
            lines.append(c.dim(f"    … and {rest} more (see --report)"))

    # --- verbose per-file detail -------------------------------------------
    if verbose and report.details:
        lines.append("")
        lines.append(f"  {c.bold('Details')}")
        shown = report.details[:_DETAIL_CAP]
        for d in shown:
            lines.append(_format_detail(d, c, dry_run=dry_run))
        rest = len(report.details) - len(shown)
        if rest > 0:
            lines.append(c.dim(f"    … and {rest} more (see --report)"))

    return "\n".join(lines)


def _format_detail(d, c: Colorizer, dry_run: bool) -> str:
    """One per-file line for the verbose detail section."""
    status = d.status
    if status == "moved":
        arrow = c.green("→")
        note = f" {c.dim('→')} {d.to_dir}"
    elif status == "would_move":
        arrow = c.cyan("·")
        note = f" {c.dim('→')} {d.to_dir}"
    elif status == "skipped":
        arrow = c.yellow("–")
        note = f" {c.dim(d.reason)}" if d.reason else ""
    elif status == "error":
        arrow = c.red("✗")
        note = f" {c.dim(d.reason)}" if d.reason else ""
    else:
        arrow = c.gray("·")
        note = ""
    return f"    {arrow} {d.file}{note}"
