"""Frontend interaction layer for the File Organizer CLI.

This package holds the user-facing pieces of the command-line interface:

* :mod:`cli.colors`    — ANSI color + style helpers (stdlib only, TTY-aware)
* :mod:`cli.progress`  — threaded spinner for live feedback during blocking stages
* :mod:`cli.summary`   — colored rendering of an ``OperationReport``

The pipeline logic itself lives in the backend ``core`` package; the
``organize.py`` entry point wires the two together.
"""

from .colors import Colorizer, supports_color
from .progress import Spinner
from .summary import format_summary

__all__ = ["Colorizer", "supports_color", "Spinner", "format_summary"]
