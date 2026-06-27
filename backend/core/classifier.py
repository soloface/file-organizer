"""Classifier — rule engine mapping files to target directories.

Also hosts config loading: because the project is stdlib-only (no PyYAML),
a small indentation-based YAML parser is included here that understands the
subset used by the config format (spec §4.1): nested mappings, block
sequences, scalars, comments.

Per spec §4.2 rule priority:
    user --config  >  built-in default.yaml  >  unmatched fallback ("misc")
"""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .scanner import FileInfo


# --------------------------------------------------------------------------- #
# Rule set + classification result
# --------------------------------------------------------------------------- #
@dataclass
class RuleSet:
    """Extension → target-folder mapping plus the fallback folder."""

    mappings: Dict[str, List[str]] = field(default_factory=dict)
    unmatched_dir: str = "misc"

    def target_for(self, ext: str) -> str:
        ext = (ext or "").lower()
        for folder, exts in self.mappings.items():
            if ext in exts:
                return folder
        return self.unmatched_dir


@dataclass
class ClassificationResult:
    file: FileInfo
    target_dir: str
    action: str = "move"   # "move" | "skip"
    reason: str = ""


class Classifier:
    """Maps each FileInfo to a target directory using a RuleSet."""

    def __init__(self, rules: RuleSet) -> None:
        self.rules = rules

    def classify(self, files: List[FileInfo]) -> List[ClassificationResult]:
        out: List[ClassificationResult] = []
        for f in files:
            target = self.rules.target_for(f.ext)
            out.append(
                ClassificationResult(file=f, target_dir=target, action="move")
            )
        return out


# --------------------------------------------------------------------------- #
# Config (parsed YAML → RuleSet + executor options)
# --------------------------------------------------------------------------- #
@dataclass
class Config:
    rules: RuleSet
    conflict_strategy: str = "rename"      # rename | skip | overwrite
    cleanup_empty_dirs: bool = True


class ConfigError(Exception):
    """Raised for a missing or malformed config file.

    ``exit_code`` maps to the CLI exit codes in spec §7 (2 = missing, 3 = bad
    format) so the frontend can surface it without re-deriving the mapping.
    """

    def __init__(self, message: str, exit_code: int = 3) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def _normalize_exts(exts: Any) -> List[str]:
    out: List[str] = []
    if exts is None:
        return out
    if not isinstance(exts, list):
        exts = [exts]
    for e in exts:
        if not isinstance(e, str):
            continue
        e = e.strip().lower()
        if not e:
            continue
        if not e.startswith("."):
            e = "." + e
        out.append(e)
    return out


def load_config(path: str) -> Config:
    """Load and validate a YAML config file into a Config object."""
    if not os.path.isfile(path):
        raise ConfigError(f"Config file not found: {path}", exit_code=2)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise ConfigError(f"Cannot read config file {path}: {exc}", exit_code=2)

    try:
        data = parse_yaml(text)
    except ConfigError:
        raise
    except Exception as exc:  # malformed YAML
        raise ConfigError(f"Failed to parse YAML in {path}: {exc}", exit_code=3)

    if not isinstance(data, dict):
        raise ConfigError(
            f"Config root must be a mapping in {path}", exit_code=3
        )

    raw_rules = data.get("rules", {}) or {}
    if not isinstance(raw_rules, dict):
        raise ConfigError("'rules' must be a mapping in config", exit_code=3)

    mappings: Dict[str, List[str]] = {}
    for folder, exts in raw_rules.items():
        mappings[str(folder)] = _normalize_exts(exts)

    unmatched = data.get("unmatched", "misc")
    if unmatched is None or str(unmatched).strip() == "":
        unmatched = "misc"

    rules = RuleSet(mappings=mappings, unmatched_dir=str(unmatched))

    conflict = str(data.get("conflict_strategy", "rename") or "rename").lower()
    if conflict not in ("rename", "skip", "overwrite"):
        conflict = "rename"

    cleanup = data.get("cleanup_empty_dirs", True)
    if not isinstance(cleanup, bool):
        cleanup = bool(cleanup)

    return Config(
        rules=rules,
        conflict_strategy=conflict,
        cleanup_empty_dirs=cleanup,
    )


# --------------------------------------------------------------------------- #
# Minimal YAML parser (stdlib only)
# Handles the subset used by config files:
#   - block mappings (key: value)
#   - block sequences (- item)
#   - arbitrary nesting via indentation
#   - scalars: str / int / float / bool / null, quoted strings
#   - full-line and trailing comments (# ...), blank lines
# It is intentionally NOT a full YAML 1.2 implementation.
# --------------------------------------------------------------------------- #
def _strip_comment(line: str) -> str:
    in_single = in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            # only treat as a comment if at line start or preceded by whitespace
            if i == 0 or line[i - 1] in (" ", "\t"):
                return line[:i]
    return line


def _tokenize(text: str) -> List[List[Any]]:
    tokens: List[List[Any]] = []  # each: [indent, content]
    for raw in text.splitlines():
        line = _strip_comment(raw).rstrip()
        if line.strip() == "":
            continue
        indent = len(line) - len(line.lstrip(" "))
        tokens.append([indent, line.strip()])
    return tokens


def _parse_scalar(text: str) -> Any:
    text = text.strip()
    if text == "":
        return ""
    if (text[0] == '"' and text[-1] == '"') or (
        text[0] == "'" and text[-1] == "'"
    ):
        return text[1:-1]
    low = text.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~", "none"):
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def _is_seq_item(content: str) -> bool:
    return content == "-" or content.startswith("- ") or content.startswith("-\t")


def _parse_node(tokens: List[List[Any]], index: int):
    """Parse one mapping or sequence node beginning at tokens[index]."""
    if index >= len(tokens):
        return None, index
    base_indent = tokens[index][0]
    if _is_seq_item(tokens[index][1]):
        return _parse_sequence(tokens, index, base_indent)
    return _parse_mapping(tokens, index, base_indent)


def _parse_sequence(tokens: List[List[Any]], index: int, base_indent: int):
    result: List[Any] = []
    i = index
    n = len(tokens)
    while i < n:
        indent, content = tokens[i]
        if indent < base_indent:
            break
        if indent > base_indent:  # not part of this sequence
            i += 1
            continue
        if not _is_seq_item(content):
            break
        if content == "-":
            # bare dash — value may be a nested block on the following lines
            i += 1
            if i < n and tokens[i][0] > base_indent:
                nested, i = _parse_node(tokens, i)
                result.append(nested)
            else:
                result.append(None)
        else:
            result.append(_parse_scalar(content[1:]))
            i += 1
    return result, i


def _parse_mapping(tokens: List[List[Any]], index: int, base_indent: int):
    result: Dict[str, Any] = {}
    i = index
    n = len(tokens)
    while i < n:
        indent, content = tokens[i]
        if indent < base_indent:
            break
        if indent > base_indent:  # not part of this mapping
            i += 1
            continue
        if _is_seq_item(content) or ":" not in content:
            break
        key, _, val = content.partition(":")
        key = key.strip()
        val = val.strip()
        if val == "":
            # nested block on following deeper-indented lines
            i += 1
            if i < n and tokens[i][0] > indent:
                nested, i = _parse_node(tokens, i)
                result[key] = nested
            else:
                result[key] = None
        else:
            result[key] = _parse_scalar(val)
            i += 1
    return result, i


def parse_yaml(text: str) -> Any:
    """Parse a YAML document (the subset described above) into Python objects."""
    tokens = _tokenize(text)
    if not tokens:
        return None
    value, _ = _parse_node(tokens, 0)
    return value
