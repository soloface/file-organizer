#!/usr/bin/env python3
"""Import + behavior smoke test for the file-organizer core library.

Stdlib only (no pytest/unittest fixtures), so it runs identically in:

  * local development      — `python deploy/scripts/smoke_test.py`
  * the Makefile           — `make smoke`
  * CI (GitHub Actions)    — before QA's `tests/` suite exists
  * the Docker dev image   — `docker compose run --rm dev ...`

It verifies the things the DevOps pipeline must keep green regardless of which
role's deliverables are present:

  1. `core` is importable (package layout is sound).
  2. The bundled default rules resolve to a real file (`default_config_path`).
  3. A dry-run over a synthetic directory classifies files into the expected
     categories and produces a `would_move` count.
  4. A missing source directory raises `NotADirectoryError` (CLI exit code 1).

Exits non-zero on any failure.
"""

import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path

# Make `core` importable whether installed (`pip install -e .`) or run from a
# source checkout.
_ROOT = Path(__file__).resolve().parents[2]          # project root
_BACKEND = _ROOT / "backend"
if _BACKEND.is_dir() and str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

import core  # noqa: E402  (import after sys.path setup)


def main() -> int:
    failures = []

    # 1. bundled default config resolves to a real file
    cfg_path = core.default_config_path()
    if not os.path.isfile(cfg_path):
        failures.append(f"bundled default config not found at {cfg_path}")

    # 2 + 3. dry-run over a synthetic directory
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("a.jpg", "b.pdf", "c.mp3", "d.mp4", "e.zip", "f.py", "weird.xyz"):
            open(os.path.join(tmp, name), "w").close()

        # Suppress the executor's per-file "[DRY-RUN] Would move ..." chatter so
        # the smoke output stays a single clean line.
        with contextlib.redirect_stdout(io.StringIO()):
            report, _reporter = core.organize(tmp, dry_run=True)
        summary = report.summary()
        categories = report.categories()

        expected = {"images", "documents", "audio", "video", "archives", "code", "misc"}
        if not expected.issubset(set(categories)):
            failures.append(f"missing expected categories; got {sorted(categories)}")

        would_move = summary.get("would_move", 0)
        if would_move != 7:
            failures.append(f"expected would_move=7, got {would_move} (summary={summary})")

    # 4. missing directory raises NotADirectoryError (CLI maps this to exit 1)
    try:
        core.organize("/definitely/does/not/exist/zzz", dry_run=True)
        failures.append("expected NotADirectoryError for a missing source directory")
    except NotADirectoryError:
        pass

    if failures:
        for msg in failures:
            print(f"SMOKE FAIL: {msg}", file=sys.stderr)
        return 1

    print("SMOKE OK: core imports, default config resolves, "
          "dry-run classifies 7 files into 7 categories.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
