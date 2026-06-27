"""Reporter — renders an OperationReport as JSON or Markdown.

Output shapes follow spec §5.4:

JSON  : timestamp / directory / dry_run / summary / categories / details / errors
Markdown: a human-readable table summary with category and error breakdowns.
"""

import json
import os

from .executor import OperationReport


class Reporter:
    def __init__(
        self,
        report: OperationReport,
        directory: str = None,
        dry_run: bool = None,
    ) -> None:
        self.report = report
        self.directory = directory if directory is not None else report.directory
        self.dry_run = dry_run if dry_run is not None else report.dry_run

    def to_dict(self) -> dict:
        r = self.report
        s = r.summary()
        return {
            "timestamp": r.timestamp,
            "directory": self.directory,
            "dry_run": self.dry_run,
            "summary": {
                "total_files": s["total_files"],
                "moved": s["moved"],
                "would_move": s["would_move"],
                "skipped": s["skipped"],
                "errors": s["errors"],
            },
            "categories": r.categories(),
            "details": [
                {
                    "file": d.file,
                    "from": d.from_dir,
                    "to": d.to_dir,
                    "status": d.status,
                }
                for d in r.details
            ],
            "errors": [
                {"file": e.file, "reason": e.reason} for e in r.errors
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def to_markdown(self) -> str:
        r = self.report
        s = r.summary()
        cats = r.categories()
        lines: list = []

        lines.append("# File Organizer 报告")
        lines.append("")
        lines.append(f"- **目录**: `{self.directory}`")
        lines.append(f"- **时间**: {r.timestamp}")
        lines.append(f"- **模式**: {'预览 (dry-run)' if self.dry_run else '执行'}")
        lines.append("")
        lines.append("## 摘要")
        lines.append("")
        lines.append("| 指标 | 数量 |")
        lines.append("|------|------|")
        lines.append(f"| 总文件数 | {s['total_files']} |")
        if self.dry_run:
            lines.append(f"| 计划移动 | {s['would_move']} |")
        else:
            lines.append(f"| 已移动 | {s['moved']} |")
        lines.append(f"| 跳过 | {s['skipped']} |")
        lines.append(f"| 错误 | {s['errors']} |")
        lines.append("")

        if cats:
            lines.append("## 分类明细")
            lines.append("")
            lines.append("| 目录 | 文件数 |")
            lines.append("|------|--------|")
            for folder in sorted(cats):
                lines.append(f"| {folder} | {cats[folder]} |")
            lines.append("")

        if r.errors:
            lines.append("## 错误")
            lines.append("")
            lines.append("| 文件 | 原因 |")
            lines.append("|------|------|")
            for e in r.errors:
                lines.append(f"| {e.file} | {e.reason} |")
            lines.append("")

        return "\n".join(lines)

    def write(self, path: str) -> str:
        """Write the report to ``path``; format chosen by extension.

        .json  → JSON,  .md/.markdown → Markdown,  other → Markdown.
        Returns the path written, or None if path was empty.
        """
        if not path:
            return None
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            content = self.to_json()
        else:
            content = self.to_markdown()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
            if not content.endswith("\n"):
                fh.write("\n")
        return path
