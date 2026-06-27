# DevOps — `deploy/`

Packaging, containerization, CI, and release automation for **file-organizer**.

This directory is the single source of truth for "make it run reliably and
repeatably". Application code lives in `backend/` (pipeline) and `frontend/`
(CLI).

## Layout

```
deploy/
├── README.md            # this file
├── PR.md                # pull-request record (branch, summary, status)
├── Dockerfile           # production image (build-once wheel, non-root)
├── docker-compose.yml   # dev + runtime harness
├── ci/
│   └── ci.yml           # canonical GitHub Actions workflow
└── scripts/
    └── smoke_test.py    # stdlib import + behavior smoke (no deps)
```

Root-level DevOps files (kept where tooling expects them):

```
pyproject.toml           # packaging: setuptools backend, zero deps, py>=3.9
setup.py                 # legacy shim (passthrough to pyproject.toml)
MANIFEST.in              # sdist manifest
Makefile                 # dev & release targets
.dockerignore            # lean Docker build context
.github/workflows/ci.yml # live CI (synced from deploy/ci/ci.yml)
```

---

## 1. Packaging

`pyproject.toml` builds with the **setuptools** backend.

- **Zero runtime dependencies** — stdlib only (spec §1.3). `dependencies = []`.
- **Python ≥ 3.9** (`requires-python = ">=3.9"`); version `1.0.0` (kept in sync
  with `VERSION` in `frontend/organize.py`).
- **Two-root layout** — code spans `backend/` and `frontend/`. A single
  `find`/`where` can't cover both, so packages are listed explicitly with
  per-package source dirs. `frontend/` is the default root so the loose
  `organize` module and the `cli` package resolve there:

  ```toml
  [tool.setuptools]
  py-modules = ["organize"]
  packages  = ["core", "config", "cli"]

  [tool.setuptools.package-dir]
  ""        = "frontend"      # organize.py + cli/
  "core"    = "backend/core"
  "config"  = "backend/config"
  ```

- **Top-level imports** — `core`, `cli`, `organize`, `config` all install as
  top-level names, matching the code's `from core import …` / `from cli import …`.
- **Bundled default rules** — `backend/config/__init__.py` makes `config` a
  package so `default.yaml` ships inside the wheel as a sibling of `core`. This
  keeps `core.default_config_path()` working after `pip install`, not just from
  a source checkout.
- **Console script** — `file-organizer = "organize:main"`, wired to the real
  CLI entry in `frontend/organize.py`. Verified end-to-end (see §Validation).

### Build

```bash
make build          # -> dist/file-organizer-1.0.0.tar.gz + .whl
# or:  python -m build
```

### Install

```bash
pip install .                                              # from a checkout
pip install dist/file_organizer-1.0.0-py3-none-any.whl     # from a wheel
file-organizer ~/Downloads --dry-run
```

> **Editable** (`pip install -e .`) works on pip ≥ 21.3 / setuptools with PEP
> 660 (the same backend that builds the wheel). Very old pip falls back to the
> deprecated `setup.py develop`, which doesn't read `[project]` — upgrade pip
> first. CI uses a plain `pip install .`, which is the verified path.

---

## 2. Container

`Dockerfile` builds the wheel inside the image and `pip install`s it — **build
once, deploy anywhere**: staging and production run the identical artifact.
Non-root runtime (UID 1001); progress/reports go to stderr/stdout.

```bash
make docker                                          # build file-organizer:1.0.0
docker build -f deploy/Dockerfile -t file-organizer:1.0.0 .

# Dry-run a mounted directory (no files moved). Drop --dry-run to apply:
docker run --rm -v "$PWD/deploy/data:/work" file-organizer:1.0.0 /work --dry-run
```

`docker-compose.yml` provides two services: `dev` (editable install + smoke
test against the mounted repo) and `run` (production image over a mounted dir).

### Health check

file-organizer is a **batch CLI**, not a long-running service, so there is no
HTTP `/health` endpoint. The equivalent reliability signal is the build-time /
CI **import smoke** plus the documented **exit codes** (0 = success, 1 = missing
dir, … 6 = partial failure). Orchestrate on those exit codes (Kubernetes
`Jobs`, cron, CI) rather than a health probe.

---

## 3. CI (GitHub Actions)

Canonical definition: `deploy/ci/ci.yml`. GitHub Actions only reads workflows
under `.github/workflows/`, so the repo also ships a synced copy there; keep
them aligned with `make ci-sync`.

Pipeline:

1. **test** (matrix Python 3.9 / 3.11 / 3.12) — `pip install .`, stdlib smoke
   test, a CLI integration check (`file-organizer --version`, a dry-run, and
   the missing-dir → exit 1 contract), then the unittest suite **if** QA has
   delivered `test_*.py` (otherwise it skips gracefully).
2. **build** — `python -m build`, verifies the wheel installs and imports, and
   uploads the `dist/` artifact.
3. **docker** — builds the image and verifies the console script + import.

Triggers: push to `main`/`master`/`feature/**`, and pull requests to
`main`/`master`.

---

## 4. Makefile targets

| Target | What it does |
|--------|--------------|
| `make help` | List targets |
| `make install` / `make install-dev` | Install / editable install |
| `make smoke` | Stdlib import + behavior smoke test |
| `make cli` | End-to-end check of the installed `file-organizer` command |
| `make test` | Unittest suite (falls back to smoke if absent) |
| `make lint` | pyflakes if installed (optional) |
| `make build` | sdist + wheel into `dist/` |
| `make docker` | Build the container image |
| `make docker-run` | Dry-run the organizer over `deploy/data` |
| `make ci-sync` | Sync `deploy/ci/ci.yml` → `.github/workflows/ci.yml` |
| `make clean` | Remove build artifacts + caches |

---

## 5. Release / rollback

1. Bump `version` in `pyproject.toml` **and** `VERSION` in
   `frontend/organize.py` (keep them in sync), plus the image `TAG` in
   `Makefile`.
2. Tag: `git tag v1.0.0 && git push --tags`.
3. CI builds `dist/` (sdist + wheel) and the container image.
4. Publish the wheel to the package index; push the image to the registry.
5. **Rollback** — re-install the previous wheel / re-deploy the previous image
   tag. The tool only *moves* files (never deletes by default), so a
   mis-organize can be reversed by re-running against the produced report.

## 6. Security

- **No secrets in the repo** — `.env*` is gitignored; credentials live in the
  environment / GitHub Secrets / a vault. This tool needs no credentials.
- **Non-root container** — runs as UID 1001.
- **Safe-by-default moves** — `rename` strategy never overwrites; mount the
  target volume read-only with `--dry-run` to preview before applying.

---

## Validation (what was verified locally)

- `python -m build` produces `file_organizer-1.0.0-py3-none-any.whl` whose
  contents are exactly `organize.py`, `cli/`, `core/`, `config/default.yaml`.
- Installing that wheel in a fresh venv: `file-organizer --version`
  → `file-organizer 1.0.0`; a dry-run classifies into the right categories
  (exit 0); a real run moves files into `images/`, `documents/`, `audio/`,
  `misc/`; a missing directory exits 1; `--report r.json` writes the spec §5.4
  report structure.
- `make smoke` / `make test` / `make help` / `make clean` all run cleanly.
- `docker build`/`docker run` and the live GitHub Actions run require Docker /
  GitHub, which aren't present in this sandbox — the Dockerfile and workflow
  are written to the verified install path (`pip wheel .` + `pip install`).
