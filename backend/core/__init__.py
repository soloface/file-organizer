"""File Organizer — backend core package.

Pipeline:  Scanner → Classifier → Executor → Reporter

The CLI entry point (``organize.py``, frontend deliverable) only needs to parse
arguments and call :func:`organize`, which wires the four stages together.
"""

import os
from typing import Optional, Tuple, Union

from .scanner import FileInfo, ScanError, Scanner, ScanResult
from .classifier import (
    ClassificationResult,
    Classifier,
    Config,
    ConfigError,
    RuleSet,
    load_config,
    parse_yaml,
)
from .executor import (
    ErrorRecord,
    Executor,
    MoveRecord,
    OperationReport,
)
from .reporter import Reporter

__all__ = [
    # scanner
    "FileInfo",
    "ScanError",
    "ScanResult",
    "Scanner",
    # classifier
    "ClassificationResult",
    "Classifier",
    "Config",
    "ConfigError",
    "RuleSet",
    "load_config",
    "parse_yaml",
    # executor
    "ErrorRecord",
    "Executor",
    "MoveRecord",
    "OperationReport",
    # reporter
    "Reporter",
    # pipeline
    "organize",
    "default_config_path",
]

# backend/config/default.yaml — two levels up from this file's parent.
_DEFAULT_CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config",
    "default.yaml",
)


def default_config_path() -> str:
    """Absolute path to the bundled default rules file."""
    return _DEFAULT_CONFIG


def organize(
    directory: str,
    config: Union[str, Config, None] = None,
    dry_run: bool = False,
    recursive: bool = False,
    include_hidden: bool = False,
    exclude: Optional[list] = None,
    conflict_strategy: Optional[str] = None,
    cleanup_empty_dirs: Optional[bool] = None,
    report_path: Optional[str] = None,
    verbose: bool = False,
    quiet: bool = False,
    out=None,
) -> Tuple[OperationReport, Reporter]:
    """Run the full organize pipeline and return (report, reporter).

    Args:
        directory:        Directory to organize.
        config:           Path to a YAML config, an already-loaded Config, or
                          None to use the bundled default rules.
        dry_run:          Plan only; do not move files.
        recursive:        Scan subdirectories.
        include_hidden:   Include dotfiles.
        exclude:          fnmatch/extension exclude patterns.
        conflict_strategy:Override config's strategy (rename|skip|overwrite).
        cleanup_empty_dirs: Override config's empty-dir cleanup flag.
        report_path:      If set, write the report here (.json/.md).
        verbose/quiet:    Logging verbosity for the executor.
        out:              Stream for dry-run/verbose messages (default stdout).
    """
    if isinstance(config, Config):
        cfg = config
    else:
        cfg = load_config(config if isinstance(config, str) else default_config_path())

    conflict = conflict_strategy if conflict_strategy is not None else cfg.conflict_strategy
    cleanup = cleanup_empty_dirs if cleanup_empty_dirs is not None else cfg.cleanup_empty_dirs

    if not os.path.isdir(directory):
        raise NotADirectoryError(directory)

    scan_result = Scanner(
        directory,
        recursive=recursive,
        include_hidden=include_hidden,
        exclude=exclude,
    ).scan()

    classifications = Classifier(cfg.rules).classify(scan_result.files)

    op_report = Executor(
        directory,
        dry_run=dry_run,
        conflict_strategy=conflict,
        cleanup_empty_dirs=cleanup,
        verbose=verbose,
        quiet=quiet,
        out=out,
    ).execute(classifications)

    # surface scan-time errors (unreadable paths) in the report
    for se in scan_result.errors:
        op_report.errors.append(ErrorRecord(se.path, f"scan error: {se.reason}"))

    reporter = Reporter(op_report)
    if report_path:
        reporter.write(report_path)
    return op_report, reporter
