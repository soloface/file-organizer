#!/usr/bin/env python3
"""File Organizer — CLI entry point (frontend deliverable).

按扩展名把目录里的文件归类到子文件夹。本模块是面向用户的命令行交互层：
参数解析 (argparse, spec §3.2)、进度反馈、彩色输出、退出码 (spec §7)。

实际的扫描 / 分类 / 执行 / 报告逻辑由后端 ``core`` 包提供；本入口负责把
参数翻译成后端调用、在阶段之间显示进度，并把 ``OperationReport`` 渲染成
人读得懂的彩色摘要。

运行::

    python3 organize.py <目录> [选项]
    python3 organize.py ~/Downloads --dry-run
    python3 organize.py ~/Documents -r -o summary.json
"""

import argparse
import errno
import os
import sys
import time
from typing import List, Optional

# --- locate the backend ``core`` package -------------------------------------
# The repo layout is::
#
#     file-organizer/
#     ├── backend/core/...     ← pipeline logic
#     └── frontend/organize.py ← this file
#
# Add ``backend/`` to sys.path so ``import core`` works no matter the cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.join(os.path.dirname(_HERE), "backend")

# Make the sibling ``frontend/cli`` package importable too (script dir is already
# on sys.path[0], but be explicit in case it is imported as a module).
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    if os.path.isdir(os.path.join(_BACKEND, "core")) and _BACKEND not in sys.path:
        sys.path.insert(0, _BACKEND)
    from core import (  # noqa: E402
        Classifier,
        ConfigError,
        ErrorRecord,
        Executor,
        OperationReport,
        Reporter,
        Scanner,
        default_config_path,
        load_config,
    )

    _BACKEND_OK = True
    _BACKEND_ERR = None
except ImportError as _exc:  # pragma: no cover - misconfigured install
    _BACKEND_OK = False
    _BACKEND_ERR = str(_exc)

from cli import Colorizer, Spinner, format_summary, supports_color  # noqa: E402

VERSION = "1.0.0"

# Exit codes — spec §7
EXIT_OK = 0
EXIT_NO_DIR = 1
EXIT_NO_CONFIG = 2
EXIT_BAD_CONFIG = 3
EXIT_NO_SPACE = 4
EXIT_NO_PERM = 5
EXIT_PARTIAL = 6


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser (argument surface per spec §3.2)."""
    p = argparse.ArgumentParser(
        prog="organize.py",
        description=(
            "按扩展名把目录里的文件归类到子文件夹。支持预览 (dry-run)、递归扫描、"
            "自定义 YAML 规则和操作报告。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  organize.py .                                  # 整理当前目录\n"
            "  organize.py ~/Downloads --dry-run              # 仅预览\n"
            "  organize.py ~/Documents -c my-rules.yaml -r    # 自定义规则 + 递归\n"
            "  organize.py . -o summary.md --exclude .DS_Store\n"
        ),
    )
    p.add_argument(
        "directory",
        help="要整理的目录路径",
    )
    p.add_argument(
        "-c",
        "--config",
        metavar="PATH",
        default=None,
        help="自定义归类规则 YAML 文件（默认使用内置规则 config/default.yaml）",
    )
    p.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="预览模式：只生成计划，不实际移动文件",
    )
    p.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="递归扫描子目录",
    )
    p.add_argument(
        "-o",
        "--report",
        metavar="PATH",
        default=None,
        help="报告输出路径（按扩展名选格式：.json / .md）",
    )
    p.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="详细输出（显示每个文件的操作）",
    )
    p.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="静默模式（除致命错误外不输出）",
    )
    p.add_argument(
        "--include-hidden",
        action="store_true",
        help="包含隐藏文件（以 . 开头）",
    )
    p.add_argument(
        "-e",
        "--exclude",
        metavar="PAT",
        action="append",
        default=[],
        help="排除的扩展名或文件名模式，可重复（如 .DS_Store 或 .jpg）",
    )
    p.add_argument(
        "--no-color",
        action="store_true",
        help="禁用彩色输出（亦可通过 NO_COLOR 环境变量）",
    )
    p.add_argument(
        "--version",
        action="version",
        version=f"file-organizer {VERSION}",
    )
    return p


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def _organize_with_progress(args, colorizer: Colorizer, stdout, stderr):
    """Run scan → classify → execute → report with stage-aware progress.

    Mirrors ``core.organize()`` but wires the stages here so we can show a
    spinner during each blocking stage (the backend stages are non-streaming).
    Returns ``(OperationReport, Reporter)``.
    """
    # Resolve config first (raises ConfigError → exit 2/3 handled by caller).
    config_path = args.config if args.config else default_config_path()
    cfg = load_config(config_path)

    directory = os.path.abspath(args.directory)
    show_progress = (not args.quiet) and supports_color(
        stderr, no_color=args.no_color
    )

    # 1) scan
    scanner = Scanner(
        directory,
        recursive=args.recursive,
        include_hidden=args.include_hidden,
        exclude=args.exclude,
    )
    sp = Spinner(
        f"Scanning {os.path.basename(directory) or directory}…",
        enabled=show_progress,
        stream=stderr,
        colorizer=colorizer,
    ).start()
    try:
        scan_result = scanner.scan()
    finally:
        sp.stop()
    file_count = len(scan_result.files)

    if file_count == 0:
        # Nothing to do — return an empty report so the caller can render it.
        empty = OperationReport(directory=directory, dry_run=args.dry_run)
        for se in scan_result.errors:
            empty.errors.append(ErrorRecord(se.path, f"scan error: {se.reason}"))
        return empty, Reporter(empty)

    # 2) classify (fast)
    sp = Spinner(
        f"Classifying {file_count} files…",
        enabled=show_progress,
        stream=stderr,
        colorizer=colorizer,
    ).start()
    try:
        classifications = Classifier(cfg.rules).classify(scan_result.files)
    finally:
        sp.stop()

    # 3) execute (the slow part). Drive the executor with quiet=True so its own
    #    plain-text logs don't leak; we render all human output ourselves.
    move_label = (
        f"Planning {len(classifications)} moves (dry-run)…"
        if args.dry_run
        else f"Moving {len(classifications)} files…"
    )
    sp = Spinner(
        move_label,
        enabled=show_progress,
        stream=stderr,
        colorizer=colorizer,
    ).start()
    try:
        executor = Executor(
            directory,
            dry_run=args.dry_run,
            conflict_strategy=cfg.conflict_strategy,
            cleanup_empty_dirs=cfg.cleanup_empty_dirs,
            verbose=False,
            quiet=True,
            out=stderr,
        )
        op_report = executor.execute(classifications)
    finally:
        sp.stop()

    # surface scan-time errors (unreadable paths) into the operation report
    for se in scan_result.errors:
        op_report.errors.append(ErrorRecord(se.path, f"scan error: {se.reason}"))

    return op_report, Reporter(op_report)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def run(args, stdout=None, stderr=None) -> int:
    """Execute the CLI for parsed *args*; return a spec §7 exit code.

    ``stdout`` / ``stderr`` are injectable for testing.
    """
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr

    if not _BACKEND_OK:
        print(
            f"error: 后端 core 包未找到（{ _BACKEND_ERR}）。\n"
            "请确保 backend/core 与本脚本位于同一项目根目录下。",
            file=stderr,
        )
        return EXIT_NO_DIR  # cannot proceed — surface as a hard error

    use_color = supports_color(stdout, no_color=args.no_color)
    c = Colorizer(enabled=use_color)
    verbose = args.verbose and not args.quiet

    start = time.monotonic()

    # --- directory existence (exit 1) --------------------------------------
    if not os.path.isdir(args.directory):
        print(
            f"{c.red('error')} 目录不存在: {args.directory}",
            file=stderr,
        )
        return EXIT_NO_DIR

    # --- pipeline (exit 2/3/4/5) -------------------------------------------
    try:
        op_report, reporter = _organize_with_progress(args, c, stdout, stderr)
    except ConfigError as exc:
        # exit_code is 2 (missing) or 3 (bad format), per the backend contract.
        print(f"{c.red('error')} {exc}", file=stderr)
        return exc.exit_code
    except PermissionError as exc:
        print(f"{c.red('error')} 权限不足: {exc}", file=stderr)
        return EXIT_NO_PERM
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            print(f"{c.red('error')} 磁盘空间不足: {exc}", file=stderr)
            return EXIT_NO_SPACE
        print(f"{c.red('error')} {exc}", file=stderr)
        return EXIT_PARTIAL

    elapsed = time.monotonic() - start

    # --- write the report file if requested --------------------------------
    if args.report:
        try:
            written = reporter.write(args.report)
        except OSError as exc:
            print(f"{c.red('error')} 无法写入报告 {args.report}: {exc}", file=stderr)
            return EXIT_PARTIAL if op_report.errors else EXIT_OK
        if not args.quiet:
            print(
                f"{c.green('✓')} 报告已写入 {c.dim(written)}",
                file=stderr,
            )

    # --- human summary (suppressed in quiet mode) --------------------------
    if not args.quiet:
        summary = format_summary(
            op_report,
            c,
            directory=args.directory,
            elapsed=elapsed,
            verbose=verbose,
        )
        print(summary, file=stdout)

    # --- exit code (spec §7): partial failure if any errors ----------------
    return EXIT_PARTIAL if op_report.errors else EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
