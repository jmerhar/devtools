#!/usr/bin/env bash
# Create the repository's virtualenv from the Python version .python-version names, using uv and
# uv's own managed interpreters, so the result never depends on whichever python3 the machine has.
#
# An existing virtualenv is kept when it is the version named, made from uv's Python, has pip, and
# runs. Otherwise it is recreated: a Python upgrade, a Homebrew update that removed the interpreter a
# virtualenv points at, a virtualenv made from Homebrew's Python, or a mix of versions left by a
# `uv run` all come out the same way. A directory without a
# pyvenv.cfg is not a virtualenv, so it is refused rather than removed.
#
# The virtualenv is created with pip, so `.venv/bin/pip` works as it always has.
#
# Usage: bin/python-venv.sh [VENV]    (from the repository root; VENV defaults to .venv)
#   UV                  the uv command (default: uv)
#   PYTHON_VERSION_FILE the file naming the version (default: .python-version)
set -euo pipefail

[ "$#" -le 1 ] || { echo "python-venv: takes one directory, not $#" >&2; exit 1; }
venv="${1:-.venv}"
uv="${UV:-uv}"
version_file="${PYTHON_VERSION_FILE:-.python-version}"

die() {
  echo "python-venv: $*" >&2
  exit 1
}

command -v "$uv" >/dev/null 2>&1 ||
  die "uv is not installed; install it with 'brew install uv' or the standalone installer (https://docs.astral.sh/uv/)"
[ -f "$version_file" ] || die "no $version_file; write the Python version the repository uses, such as 3.14"

version=$(tr -d '[:space:]' < "$version_file")
[[ $version =~ ^[0-9]+\.[0-9]+$ ]] ||
  die "$version_file must hold a major and minor version, such as 3.14; it holds '$version'"

# Whether the virtualenv exists, names the version (its patch level may differ), was made from
# uv's managed Python rather than another installation, has pip, and has a working interpreter.
# uv says where its managed Pythons are: that differs between a laptop and a CI runner.
usable() {
  local found home managed
  [ -f "$venv/pyvenv.cfg" ] || return 1
  found=$(sed -n 's/^version_info = //p' "$venv/pyvenv.cfg")
  # uv records major.minor; another installer may record the patch level too.
  [[ $found == "$version" || $found == "$version."* ]] || return 1
  home=$(sed -n 's/^home = //p' "$venv/pyvenv.cfg")
  managed=$("$uv" python dir 2>/dev/null) || return 1
  [ -n "$managed" ] && [[ $home == "$managed"/* ]] || return 1
  [ -x "$venv/bin/pip" ] || return 1
  "$venv/bin/python" -c 'import sys' >/dev/null 2>&1
}

# A symbolic link is refused as well: uv would clear the directory it points at.
if [ -L "$venv" ] || { [ -e "$venv" ] && [ ! -f "$venv/pyvenv.cfg" ]; }; then
  die "$venv is not a virtual environment directory; move it aside and run again"
fi

if usable; then
  echo "python-venv: $venv is Python $version"
  exit 0
fi

if [ -e "$venv" ]; then
  echo "python-venv: recreating $venv for Python $version"
else
  echo "python-venv: creating $venv for Python $version"
fi
"$uv" python install "$version"
"$uv" venv --clear --managed-python --python "$version" --seed "$venv"

usable || die "$venv is not Python $version after creating it"
echo "python-venv: $venv is Python $version"
