PYTHON  ?= python3
PREFIX  ?= $(HOME)/.local
BINDIR  := $(PREFIX)/bin
APPDIR  := $(PREFIX)/share/applications
APP_ID  := org.example.MdView
VENV    := .venv
RUFF    := $(VENV)/bin/ruff

.DEFAULT_GOAL := help
.PHONY: help run check lint format install uninstall clean distclean

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-10s %s\n", $$1, $$2}'

run: ## Run the viewer (open a file with FILE=notes.md)
	$(PYTHON) mdview.py $(FILE)

# --system-site-packages: PyGObject and the GTK bindings come from apt.
$(VENV)/.stamp:
	$(PYTHON) -m venv --system-site-packages $(VENV)
	$(VENV)/bin/pip install --quiet --upgrade pip ruff
	touch $@

check: lint ## Syntax check, lint and format check
	$(PYTHON) -m py_compile mdview.py

lint: $(VENV)/.stamp ## Lint with ruff (sets up .venv on first use)
	$(RUFF) check .
	$(RUFF) format --check .

format: $(VENV)/.stamp ## Format and auto-fix with ruff
	$(RUFF) format .
	$(RUFF) check --fix .

install: ## Install to ~/.local (override with PREFIX=...)
	install -Dm755 mdview.py $(DESTDIR)$(BINDIR)/mdview
	install -Dm644 data/$(APP_ID).desktop $(DESTDIR)$(APPDIR)/$(APP_ID).desktop
	-update-desktop-database -q $(DESTDIR)$(APPDIR)

uninstall: ## Remove what install added
	rm -f $(DESTDIR)$(BINDIR)/mdview $(DESTDIR)$(APPDIR)/$(APP_ID).desktop
	-update-desktop-database -q $(DESTDIR)$(APPDIR)

clean: ## Remove caches and build output
	rm -rf __pycache__ .ruff_cache build dist *.egg-info

distclean: clean ## Also remove the dev venv
	rm -rf $(VENV)
