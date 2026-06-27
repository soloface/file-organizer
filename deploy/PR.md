# Pull Request — file-organizer DevOps

## Branch / commits

- **Base:** `main` (`f2db076` — project import: backend pipeline + frontend CLI + spec)
- **Head:** `feature/file-organizer-devops` (`b82d4b6` — DevOps infrastructure)

The head branch diff is exactly the DevOps deliverables (14 files, +895 lines).

## PR title

```
feat(devops): packaging, Dockerfile, CI, Makefile, release tooling
```

## What this PR adds

| Artifact | Purpose |
|----------|---------|
| `pyproject.toml` | setuptools packaging — zero deps, py≥3.9, two-root layout (backend/ + frontend/), `file-organizer` console script |
| `setup.py` | legacy shim (passthrough to pyproject) |
| `MANIFEST.in` | sdist manifest (backend + frontend sources) |
| `backend/config/__init__.py` | makes `config` a package so `default.yaml` ships in the wheel (sibling of `core`) |
| `Makefile` | install / smoke / cli / test / lint / build / docker / ci-sync / clean |
| `deploy/Dockerfile` | build-once wheel install, non-root (UID 1001), build-time smoke |
| `deploy/docker-compose.yml` | `dev` (editable + smoke) + `run` (prod image over a mount) |
| `deploy/ci/ci.yml` + `.github/workflows/ci.yml` | test (3.9/3.11/3.12) + build + docker jobs |
| `deploy/scripts/smoke_test.py` | stdlib import + behavior gate (runs with no deps) |
| `deploy/README.md` | packaging / container / CI / release / security docs |
| `.gitignore`, `.dockerignore`, root `README.md` | repo hygiene + project overview |

## Validation (run locally)

- `python -m build` → `file_organizer-1.0.0-py3-none-any.whl` (contents:
  `organize.py`, `cli/`, `core/`, `config/default.yaml`).
- `pip install .` (modern pip, as CI uses) → `file-organizer 1.0.0`; dry-run
  classifies correctly (exit 0); real run moves files into category folders;
  missing dir → exit 1; `--report r.json` writes the spec §5.4 structure.
- `make smoke` / `make test` / `make help` / `make cli` / `make clean` pass.
- All YAML files parse.
- **Not run here:** `docker build`/`run` and the live GitHub Actions workflow —
  Docker and GitHub are not available in this sandbox. The Dockerfile and
  workflow are written to the same verified install path (`pip wheel .` +
  `pip install`).

## ⚠️ Push / PR status: blocked in this sandbox

This environment has **no `gh` CLI and no configured git remote**, so the branch
cannot be pushed and the PR cannot be opened from here. The work is complete and
committed locally on `feature/file-organizer-devops`.

To publish (on a machine with `gh` and push access):

```bash
cd ~/Desktop/CodingWorkspace/file-organizer

# 1. point at the GitHub repo (first time only)
git remote add origin git@github.com:CodingTeam/file-organizer.git

# 2. push the base + feature branch
git push -u origin main
git push -u origin feature/file-organizer-devops

# 3. open the PR
gh pr create \
  --base main \
  --head feature/file-organizer-devops \
  --title "feat(devops): packaging, Dockerfile, CI, Makefile, release tooling" \
  --body "See deploy/PR.md for the change summary and validation status."
```

Record the returned PR URL here once opened:

```
PR URL: (pending — push blocked in sandbox)
```
