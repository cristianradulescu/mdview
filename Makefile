PYTHON  ?= python3
PREFIX  ?= $(HOME)/.local
BINDIR  := $(PREFIX)/bin
LIBDIR  := $(PREFIX)/lib/mdview
APPDIR  := $(PREFIX)/share/applications
ICONDIR := $(PREFIX)/share/icons/hicolor
APP_ID  := io.github.cristianradulescu.MdView
VENV    := .venv
RUFF    := $(VENV)/bin/ruff

.DEFAULT_GOAL := help
.PHONY: help run check lint format install uninstall clean distclean

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-10s %s\n", $$1, $$2}'

run: ## Run the viewer (open a file with FILE=notes.md)
	$(PYTHON) -m mdview $(FILE)

# --system-site-packages: PyGObject and the GTK bindings come from apt.
$(VENV)/.stamp:
	$(PYTHON) -m venv --system-site-packages $(VENV)
	$(VENV)/bin/pip install --quiet --upgrade pip ruff
	touch $@

check: lint ## Syntax check, lint and format check
	$(PYTHON) -m compileall -q mdview

lint: $(VENV)/.stamp ## Lint with ruff (sets up .venv on first use)
	$(RUFF) check .
	$(RUFF) format --check .

format: $(VENV)/.stamp ## Format and auto-fix with ruff
	$(RUFF) format .
	$(RUFF) check --fix .

# Absolute Exec/TryExec: GNOME Shell's PATH often lacks ~/.local/bin, and GLib
# hides desktop entries whose program it cannot find (no app grid entry, no icon).
install: ## Install to ~/.local (override with PREFIX=...)
	rm -rf $(DESTDIR)$(LIBDIR)
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/mdview mdview/*.py
	install -d $(DESTDIR)$(BINDIR)
	sed 's|@LIBDIR@|$(LIBDIR)|' data/mdview.in > $(DESTDIR)$(BINDIR)/mdview
	chmod 755 $(DESTDIR)$(BINDIR)/mdview
	install -d $(DESTDIR)$(APPDIR)
	sed -e 's|^Exec=mdview|TryExec=$(BINDIR)/mdview\nExec=$(BINDIR)/mdview|' \
		data/$(APP_ID).desktop > $(DESTDIR)$(APPDIR)/$(APP_ID).desktop
	chmod 644 $(DESTDIR)$(APPDIR)/$(APP_ID).desktop
	install -Dm644 data/icons/hicolor/scalable/apps/$(APP_ID).svg \
		$(DESTDIR)$(ICONDIR)/scalable/apps/$(APP_ID).svg
	-update-desktop-database -q $(DESTDIR)$(APPDIR)
	-gtk4-update-icon-cache -q -t -f $(DESTDIR)$(ICONDIR)

uninstall: ## Remove what install added
	rm -rf $(DESTDIR)$(LIBDIR)
	rm -f $(DESTDIR)$(BINDIR)/mdview $(DESTDIR)$(APPDIR)/$(APP_ID).desktop \
		$(DESTDIR)$(ICONDIR)/scalable/apps/$(APP_ID).svg
	-update-desktop-database -q $(DESTDIR)$(APPDIR)
	-gtk4-update-icon-cache -q -t -f $(DESTDIR)$(ICONDIR)

clean: ## Remove caches and build output
	rm -rf __pycache__ .ruff_cache build dist *.egg-info

distclean: clean ## Also remove the dev venv
	rm -rf $(VENV)
