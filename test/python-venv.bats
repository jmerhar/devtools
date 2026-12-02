#!/usr/bin/env bats
# shellcheck disable=SC2016  # the uv stand-in is written literally, to expand when it runs
# bin/python-venv.sh, with a uv stand-in that records its calls and makes the virtualenv's files.

load test_helper

setup() {
  setup_repo
  export STUB_LOG="$BATS_TEST_TMPDIR/calls"
  : > "$STUB_LOG"
  STUBS="$BATS_TEST_TMPDIR/stubs"
  mkdir -p "$STUBS"
  export STUB_UV_DIR=/stub/uv/python
  cat > "$STUBS/uv" <<'SH'
#!/usr/bin/env bash
echo "uv $*" >> "$STUB_LOG"
case "$1" in
  python)
    if [ "$2" = dir ]; then echo "$STUB_UV_DIR"; exit 0; fi
    [ -z "${STUB_INSTALL_FAILS:-}" ] || exit 3
    exit 0 ;;
  venv)
    version="" dir=""
    while [ "$#" -gt 0 ]; do
      case "$1" in
        --python) version="$2"; shift ;;
        --*) ;;
        venv) ;;
        *) dir="$1" ;;
      esac
      shift
    done
    rm -rf "$dir"
    mkdir -p "$dir/bin"
    printf '#!/bin/sh\nexit 0\n' > "$dir/bin/python"
    chmod +x "$dir/bin/python"
    printf '#!/bin/sh\nexit 0\n' > "$dir/bin/pip"
    chmod +x "$dir/bin/pip"
    printf 'home = /stub/uv/python/cpython-3.14/bin\nversion_info = %s\n' "$version" > "$dir/pyvenv.cfg"
    exit 0 ;;
esac
exit 2
SH
  chmod +x "$STUBS/uv"
  export UV="$STUBS/uv"
  echo 3.14 > .python-version
}

# Makes a virtualenv as uv would name it: its version and an interpreter that runs.
make_venv() {
  mkdir -p "$1/bin"
  printf '#!/bin/sh\nexit 0\n' > "$1/bin/python"
  chmod +x "$1/bin/python"
  printf '#!/bin/sh\nexit 0\n' > "$1/bin/pip"
  chmod +x "$1/bin/pip"
  printf 'home = /stub/uv/python/cpython-3.14/bin\nversion_info = %s\n' "$2" > "$1/pyvenv.cfg"
}

# How many calls to a uv subcommand were logged; zero when uv was never called.
uv_calls() {
  local n
  n=$(grep -c "^uv $1" "$STUB_LOG" 2>/dev/null) || n=0
  echo "$n"
}

@test "creates the virtualenv from the version named, installing that Python first" {
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"creating .venv for Python 3.14"* ]]
  [ "$(sed -n 1p "$STUB_LOG")" = "uv python install 3.14" ]
  grep -qx "uv venv --clear --managed-python --python 3.14 --seed .venv" "$STUB_LOG"
  [ -f .venv/pyvenv.cfg ]
}

@test "keeps a virtualenv that names the version and runs, without building another" {
  make_venv .venv 3.14.10
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *".venv is Python 3.14"* ]]
  [ "$(uv_calls venv)" -eq 0 ]
}

@test "keeps a virtualenv made from uv's Python wherever uv keeps its managed Pythons" {
  export STUB_UV_DIR=/runner/tool-cache/uv/python
  make_venv .venv 3.14.10
  sed -i.bak 's#home = .*#home = /runner/tool-cache/uv/python/cpython-3.14.10/bin#' .venv/pyvenv.cfg
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *".venv is Python 3.14"* ]]
  [ "$(uv_calls venv)" -eq 0 ]
}

@test "accepts the major and minor version uv records" {
  make_venv .venv 3.14
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [ "$(uv_calls venv)" -eq 0 ]
}

@test "recreates a virtualenv for another version" {
  make_venv .venv 3.13.4
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.14"* ]]
  grep -qx "uv venv --clear --managed-python --python 3.14 --seed .venv" "$STUB_LOG"
}

@test "does not mistake 3.1 for 3.14" {
  make_venv .venv 3.1
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv"* ]]
}

@test "recreates a virtualenv whose interpreter no longer runs" {
  make_venv .venv 3.14
  rm .venv/bin/python
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.14"* ]]
}

@test "refuses a directory that is not a virtual environment, and leaves it alone" {
  mkdir -p .venv
  echo keep > .venv/important
  run_script bin/python-venv.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *".venv is not a virtual environment directory"* ]]
  [ "$(cat .venv/important)" = keep ]
  [ ! -s "$STUB_LOG" ]
}

@test "a failed install leaves the existing virtualenv in place" {
  make_venv .venv 3.13.4
  STUB_INSTALL_FAILS=1 run_script bin/python-venv.sh
  [ "$status" -ne 0 ]
  [ "$(uv_calls venv)" -eq 0 ]
  grep -q "version_info = 3.13.4" .venv/pyvenv.cfg
}

@test "refuses a version file that is not major and minor" {
  echo 3.14.2 > .python-version
  run_script bin/python-venv.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *"must hold a major and minor version, such as 3.14; it holds '3.14.2'"* ]]
  [ ! -s "$STUB_LOG" ]
}

@test "refuses a repository with no version file" {
  rm .python-version
  run_script bin/python-venv.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *"no .python-version"* ]]
}

@test "names the install that is missing when uv is absent" {
  UV="$BATS_TEST_TMPDIR/no-such-uv" run_script bin/python-venv.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *"uv is not installed"* ]]
  [[ "$output" == *"brew install uv"* ]]
}

@test "reads the version file named by PYTHON_VERSION_FILE" {
  echo 3.13 > versions.txt
  PYTHON_VERSION_FILE=versions.txt run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  grep -qx "uv venv --clear --managed-python --python 3.13 --seed .venv" "$STUB_LOG"
}

@test "does not keep a virtualenv whose version only starts like the one named" {
  make_venv .venv 3.140
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.14"* ]]
}

@test "does not keep a virtualenv of 3.14 when the version file names 3.1" {
  echo 3.1 > .python-version
  make_venv .venv 3.14
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.1"* ]]
}

@test "refuses a symbolic link to a virtualenv and leaves its target alone" {
  mkdir -p "$BATS_TEST_TMPDIR/elsewhere"
  make_venv "$BATS_TEST_TMPDIR/elsewhere" 3.13.4
  echo keep > "$BATS_TEST_TMPDIR/elsewhere/notes.txt"
  ln -s "$BATS_TEST_TMPDIR/elsewhere" .venv
  run_script bin/python-venv.sh
  [ "$status" -eq 1 ]
  [[ "$output" == *".venv is not a virtual environment directory"* ]]
  [ "$(cat "$BATS_TEST_TMPDIR/elsewhere/notes.txt")" = keep ]
  [ ! -s "$STUB_LOG" ]
}

@test "takes one directory, and refuses more" {
  run_script bin/python-venv.sh one two
  [ "$status" -eq 1 ]
  [[ "$output" == *"takes one directory, not 2"* ]]
  [ ! -s "$STUB_LOG" ]
}

@test "recreates a virtualenv made from Homebrew's Python, even for the version named" {
  make_venv .venv 3.14.10
  printf 'home = /opt/homebrew/opt/python@3.14/bin\nversion_info = 3.14.10\n' > .venv/pyvenv.cfg
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.14"* ]]
}

@test "recreates a virtualenv that has no pip" {
  make_venv .venv 3.14
  rm .venv/bin/pip
  run_script bin/python-venv.sh
  [ "$status" -eq 0 ]
  [[ "$output" == *"recreating .venv for Python 3.14"* ]]
}
