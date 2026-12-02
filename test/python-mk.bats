#!/usr/bin/env bats
# make/python.mk, included by a scratch repository the way devtools.mk includes it, with the uv
# stand-in from python-venv.bats in place of uv.

load test_helper

setup() {
  setup_repo
  export STUB_LOG="$BATS_TEST_TMPDIR/calls"
  export STUB_UV_DIR=/stub/uv/python
  : > "$STUB_LOG"
  STUBS="$BATS_TEST_TMPDIR/stubs"
  mkdir -p "$STUBS" .devtools/make .devtools/bin
  cp "$DEVTOOLS_ROOT/make/devtools.mk" "$DEVTOOLS_ROOT/make/python.mk" .devtools/make/
  cp "$DEVTOOLS_ROOT/bin/python-venv.sh" "$DEVTOOLS_ROOT/bin/check-python.py" .devtools/bin/
  cat > "$STUBS/uv" <<'SH'
#!/usr/bin/env bash
echo "uv $*" >> "$STUB_LOG"
case "$1" in
  python)
    if [ "$2" = dir ]; then echo "$STUB_UV_DIR"; exit 0; fi
    exit 0 ;;
  venv)
    dir="${@: -1}"; version=""
    while [ "$#" -gt 0 ]; do [ "$1" = --python ] && version="$2"; shift; done
    mkdir -p "$dir/bin"
    printf '#!/bin/sh\nexit 0\n' > "$dir/bin/python"; chmod +x "$dir/bin/python"
    printf '#!/bin/sh\nexit 0\n' > "$dir/bin/pip"; chmod +x "$dir/bin/pip"
    printf 'home = /stub/uv/python/cpython-3.14/bin\nversion_info = %s\n' "$version" > "$dir/pyvenv.cfg"
    exit 0 ;;
esac
exit 2
SH
  chmod +x "$STUBS/uv"
  export UV="$STUBS/uv"
  echo 3.14 > .python-version
  printf '[fetch]\n' > devtools.toml
  cat > Makefile <<'MAKE'
.DEFAULT_GOAL := help
include .devtools/make/devtools.mk

show-path:
	@echo "$$PATH"
MAKE
  touch -t 202001010000 devtools.toml Makefile
}

@test "make venv creates the virtualenv from .python-version" {
  run make venv
  [ "$status" -eq 0 ]
  [[ "$output" == *"creating .venv for Python 3.14"* ]]
  grep -qx "uv venv --clear --managed-python --python 3.14 --seed .venv" "$STUB_LOG"
}

@test "recipes run with the virtualenv's bin first on PATH" {
  mkdir -p .venv/bin
  run make show-path
  [ "$status" -eq 0 ]
  [[ "$output" == "$(pwd -P)/.venv/bin:"* ]]
}

@test "make check-python runs the check" {
  run make check-python
  [ "$status" -eq 0 ]
  [[ "$output" == *"Python 3.14 agrees across the repository"* ]]
}

@test "make check-python fails when the repository disagrees" {
  printf 'FROM python:3.13\n' > Dockerfile
  printf '[python]\ndockerfiles = ["Dockerfile"]\n' > devtools.toml
  run make check-python
  [ "$status" -ne 0 ]
  [[ "$output" == *"Dockerfile builds on python:3.13, not 3.14"* ]]
}

@test "make venv names the file to add when the script is not fetched" {
  rm .devtools/bin/python-venv.sh
  run make venv
  [ "$status" -ne 0 ]
  [[ "$output" == *"add bin/python-venv.sh to [fetch] files"* ]]
}

@test "help lists the Python targets under their heading" {
  run make help
  [[ "$output" == *"Python"* ]]
  [[ "$output" == *"make venv"* ]]
  [[ "$output" == *"make check-python"* ]]
}

@test "the Python recipes run the virtualenv's interpreter even with another python3 first on PATH" {
  # A recipe without shell metacharacters is run by make itself, which ignores a PATH it exported.
  # The stand-in python3 fails loudly, so a run that picks it up does not pass.
  mkdir -p "$STUBS/other" .venv/bin
  ln -s "$(command -v python3)" .venv/bin/python
  printf '#!/bin/sh\necho WRONG-INTERPRETER\nexit 1\n' > "$STUBS/other/python3"
  chmod +x "$STUBS/other/python3"
  PATH="$STUBS/other:$PATH" run make check-python
  [ "$status" -eq 0 ]
  [[ "$output" == *"agrees across the repository"* ]]
  [[ "$output" != *WRONG-INTERPRETER* ]]
}
