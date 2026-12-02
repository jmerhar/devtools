# Python for repositories that use jmerhar/devtools, included by devtools.mk when the fetcher has
# fetched this file (listed in [fetch] files, with bin/python-venv.sh and bin/check-python.py). The
# version is declared once, in .python-version; the virtualenv is built from it with uv, and
# check-python compares everything else with it:
#
#   [fetch]
#   files = ["make/devtools.mk", "make/python.mk", "bin/python-venv.sh", "bin/check-python.py"]
#
#   make venv           create .venv from .python-version, or recreate it when it is another version
#   make check-python   check that the Dockerfiles, requires-python and CI agree with it
#
# A repository's install target depends on venv: `install: venv`. The virtualenv's interpreter is
# named explicitly in the recipes that run Python, because make runs a recipe without a shell
# metacharacter itself, and then ignores a PATH it has exported. Anything a recipe runs through the
# shell, and the fetched scripts, see the virtualenv's bin first on PATH.

VENV ?= .venv
VENV_DIR := $(abspath $(VENV))

# The interpreter the recipes run: the virtualenv's once it exists, otherwise the one on PATH.
DEVTOOLS_PYTHON = $(if $(wildcard $(VENV_DIR)/bin/python),$(VENV_DIR)/bin/python,python3)

export PATH := $(VENV_DIR)/bin:$(PATH)

.PHONY: venv check-python

##@ Python

venv: ## Create .venv from the Python version .python-version names, with uv
	@test -f $(DEVTOOLS_BIN)/python-venv.sh || { echo "venv: needs $(DEVTOOLS_BIN)/python-venv.sh; add bin/python-venv.sh to [fetch] files" >&2; exit 1; }
	@$(DEVTOOLS_BIN)/python-venv.sh $(VENV)

check-python: ## Check the Dockerfiles, requires-python and CI agree with .python-version
	@test -f $(DEVTOOLS_BIN)/check-python.py || { echo "check-python: needs $(DEVTOOLS_BIN)/check-python.py; add bin/check-python.py to [fetch] files" >&2; exit 1; }
	@$(DEVTOOLS_PYTHON) $(DEVTOOLS_BIN)/check-python.py
