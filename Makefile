# File Organizer — developer & release automation.
#
# Usage:
#   make help        list targets
#   make smoke       quick import + behavior check (stdlib, no deps)
#   make test        run the unittest suite if QA's tests/ exists
#   make build       build sdist + wheel into dist/
#   make docker      build the container image
#
# All targets are safe to run repeatedly. Requires Python 3.9+ (stdlib only).

PYTHON ?= python3
PIP    ?= $(PYTHON) -m pip

IMAGE  ?= file-organizer
TAG    ?= 1.0.0

.DEFAULT_GOAL := help

.PHONY: help install install-dev smoke test cli lint build docker docker-run ci-sync clean

help:  ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install:  ## Install the package into the active environment
	$(PIP) install .

install-dev:  ## Editable install for development (needs pip>=21.3 / PEP 660)
	$(PIP) install -e .

smoke:  ## Run the stdlib import + behavior smoke test
	$(PYTHON) deploy/scripts/smoke_test.py

test:  ## Run the unittest suite (falls back to smoke if no tests yet)
	@if find . -path ./.git -prune -o -name 'test_*.py' -print | grep -q .; then \
		echo "Running unittest suite..."; \
		$(PYTHON) -m unittest discover -s . -p 'test_*.py' -v; \
	else \
		echo "No test_*.py found yet (QA deliverable) — running smoke test instead."; \
		$(MAKE) smoke; \
	fi

cli:  ## End-to-end check of the installed `file-organizer` command
	@D=$$(mktemp -d); : > $$D/a.jpg; : > $$D/weird.xyz; \
	echo "  version:"; file-organizer --version; \
	echo "  dry-run (expect exit 0):"; file-organizer $$D --dry-run --no-color --quiet; \
	set +e; file-organizer /no/such/dir/zzz --no-color --quiet; code=$$?; set -e; \
	test $$code -eq 1 && echo "  missing-dir exit code: 1 ✓" || { echo "  expected exit 1, got $$code"; exit 1; }; \
	rm -rf $$D

lint:  ## Lint with pyflakes if installed (optional; zero-dep project)
	@if $(PYTHON) -c "import pyflakes" 2>/dev/null; then \
		$(PYTHON) -m pyflakes backend/; \
	else \
		echo "(pyflakes not installed; skipped lint)"; \
	fi

build:  ## Build sdist + wheel into dist/
	$(PYTHON) -m pip install --quiet --upgrade build
	$(PYTHON) -m build

docker:  ## Build the container image (requires Docker)
	docker build -f deploy/Dockerfile -t $(IMAGE):$(TAG) .

docker-run:  ## Dry-run the organizer over deploy/data inside Docker
	@mkdir -p deploy/data
	docker run --rm -v "$(CURDIR)/deploy/data:/work" $(IMAGE):$(TAG) \
		/work --dry-run --no-color

ci-sync:  ## Sync canonical CI (deploy/ci) to .github/workflows
	@mkdir -p .github/workflows
	@cp deploy/ci/ci.yml .github/workflows/ci.yml
	@echo "Synced deploy/ci/ci.yml -> .github/workflows/ci.yml"

clean:  ## Remove build/test artifacts
	rm -rf dist build
	find . -type d -name '*.egg-info' -not -path '*/.git/*' -prune -exec rm -rf {} +
	find . -type d -name __pycache__ -not -path '*/.git/*' -prune -exec rm -rf {} +
	find . -type f -name '*.py[cod]' -not -path '*/.git/*' -delete
