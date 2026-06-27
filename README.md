# File Organizer

A zero-dependency command-line tool that scans a directory and organizes files
into subfolders by extension. Pure Python standard library (Python 3.9+) —
**no `pip install` required** to run from source.

> 📐 Architecture spec: [`spec.md`](spec.md)
> ⚙️ Core library: [`backend/README.md`](backend/README.md)
> 🎨 CLI / presentation: [`frontend/README.md`](frontend/README.md)
> 🚀 Packaging / Docker / CI / release: [`deploy/README.md`](deploy/README.md)

## Features

- **Organize by extension** — images, documents, audio, video, archives, code,
  with a `misc/` fallback for anything unmatched.
- **Dry-run** — preview every move before touching the filesystem.
- **Custom rules** — override the bundled defaults with a YAML config file.
- **Safe by default** — never overwrites; name collisions get `_1`, `_2`…
  suffixes (`rename` strategy).
- **Reports** — emit a JSON or Markdown summary of what moved / was skipped.
- **Nice terminal UX** — colored output + progress spinner (auto-disables when
  piped / `NO_COLOR`).

## Quickstart (from source)

```bash
# Preview what would happen (no files moved)
python3 frontend/organize.py ~/Downloads --dry-run

# Organize the current directory (real moves), recursive, with a JSON report
python3 frontend/organize.py ~/Documents --recursive --report summary.json

# Custom rules + excludes
python3 frontend/organize.py . -c my-rules.yaml --exclude .DS_Store
```

`organize.py` self-locates its sibling `backend/`, so it runs from any cwd.

## Install as a package

```bash
pip install .                 # installs core + cli + the `file-organizer` command
file-organizer ~/Downloads --dry-run
```

## Development

```bash
make help          # list all targets
make install-dev   # editable install (needs pip>=21.3 / PEP 660)
make smoke         # stdlib import + behavior smoke test
make cli           # end-to-end check of the installed `file-organizer`
make test          # unittest suite (when QA delivers tests/)
make build         # sdist + wheel -> dist/
make docker        # build the container image
```

See [`deploy/README.md`](deploy/README.md) for CI, container, and release flows.

## Project layout

```
file-organizer/
├── backend/
│   ├── core/            # scanner, classifier, executor, reporter (pipeline)
│   └── config/          # default rules (default.yaml) — shipped as package data
├── frontend/
│   ├── organize.py      # CLI entry (argparse + exit codes + progress/color)
│   └── cli/             # colors, progress spinner, summary rendering
├── deploy/              # DevOps: packaging, Docker, CI, release docs
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── ci/ci.yml        # canonical GitHub Actions workflow
│   ├── scripts/         # smoke test
│   ├── README.md        # packaging / Docker / CI / release
│   └── PR.md            # PR record
├── pyproject.toml       # packaging metadata (setuptools, zero deps, py>=3.9)
├── setup.py             # legacy shim
├── Makefile             # dev & release automation
└── spec.md
```

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Source directory does not exist |
| 2 | Config file missing |
| 3 | Config file malformed |
| 4 | Out of disk space |
| 5 | Permission denied |
| 6 | Some operations failed (see the report) |

## License

MIT.
