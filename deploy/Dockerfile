# syntax=docker/dockerfile:1
#
# file-organizer container image.
#
# Build (from repo root):
#   docker build -f deploy/Dockerfile -t file-organizer:1.0.0 .
#   # or:  make docker
#
# Run (organize a mounted directory):
#   docker run --rm -v "$PWD/deploy/data:/work" file-organizer:1.0.0 /work --dry-run
#
# Design (DevOps rules from the agent brief):
#   * Build once, deploy anywhere — the wheel is built inside the image and
#     `pip install`-ed, so staging and production run the identical artifact.
#   * Zero runtime dependencies — stdlib only; no apt packages, no pip deps.
#   * Logs to stdout/stderr — the tool's progress/summary go to stderr, reports
#     to stdout, so a log driver (docker logs, Loki, …) decides routing.
#   * Non-root runtime — drops to UID 1001.
#   * Fail fast — the build-time smoke runs the console script + asserts the
#     bundled default rules resolve.

FROM python:3.11-slim AS base

LABEL org.opencontainers.image.title="file-organizer" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.description="Organize files into folders by extension (zero-dep Python CLI)" \
      org.opencontainers.image.source="https://github.com/CodingTeam/file-organizer"

# Treat Python as a dumb container: unbuffered, no bytecode, no pip cache.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Copy packaging metadata + both source roots, then build a wheel and install
# it. A real wheel (not editable) means the image ships an installable artifact
# identical to what CI releases.
COPY pyproject.toml setup.py MANIFEST.in README.md ./
COPY backend ./backend
COPY frontend ./frontend

RUN pip wheel . --no-deps --wheel-dir /tmp/wheels \
    && pip install --no-cache-dir /tmp/wheels/file_organizer-*.whl \
    && rm -rf /tmp/wheels

# Build-time smoke: the console script runs and the bundled default rules
# resolve. If this fails, the image build fails.
RUN file-organizer --version \
    && python -c "import core, os; assert os.path.exists(core.default_config_path()); print('image import OK')"

# Non-root runtime.
RUN useradd --create-home --uid 1001 organizer
USER organizer

# /work is the conventional mount point for the directory to organize.
WORKDIR /work

ENTRYPOINT ["file-organizer"]
CMD ["--help"]
