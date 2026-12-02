#!/usr/bin/env python3
"""Check that a repository agrees with itself about its Python version.

The version is declared once, in .python-version (major and minor, such as 3.14). Everything else
must agree with it:

- every Dockerfile listed in [python] dockerfiles names a python base image of that version, in
  each of its FROM lines that uses Python;
- every pyproject.toml listed in [python] pyprojects accepts that version in its requires-python;
- every `python-version:` value in .github/workflows names that version, so CI reads the file's
  value or a literal that matches it; a value that is an expression is left to the workflow;
- [ci] python in devtools.toml, if set, names that version.

requires-python is checked against the version rather than equated with it: a repository may raise
.python-version before its dependencies accept the new version, and the requirement follows once
they do.

    [python]
    dockerfiles = ["Dockerfile"]          # optional: Dockerfiles that build the repository
    pyprojects = ["backend/pyproject.toml"] # optional: packages whose requires-python must admit it

Usage: bin/check-python.py    (from the repository root)
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

VERSION_FILE = ".python-version"
CONFIG = "devtools.toml"
WORKFLOWS = ".github/workflows"
TABLE_KEYS = {"dockerfiles", "pyprojects"}
#: One clause of a requires-python specifier, such as ">=3.14".
CLAUSE = re.compile(r"\s*(>=|<=|==|!=|~=|>|<)\s*(\d+(?:\.\d+)*(?:\.\*)?)\s*")
#: A Python base image's tag, after the image name: 3.14, 3.14-slim, 3.14.2-trixie, 3.14@sha256:...
PYTHON_TAG = re.compile(r"(\d+\.\d+)(?:[.\-@].*)?")
#: The image reference of a base image whose name ends in python, from any registry.
PYTHON_IMAGE = re.compile(r"(?:^|/)python:(.*)")
#: A workflow's python-version value on one line, which may be a list item's key.
WORKFLOW_VERSION = re.compile(
    r"""^[ \t]*(?:-[ \t]+)?python-version:[ \t]*(.*?)[ \t]*(?:#.*)?$""", re.MULTILINE
)


class CheckError(Exception):
    """A problem with the repository's configuration, reported as one line."""


def parse_version(text: str) -> tuple[int, ...]:
    """A dotted version as a tuple of integers."""
    return tuple(int(part) for part in text.split("."))


def pad(a: tuple[int, ...], b: tuple[int, ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Both versions padded with zeros to the same length, so 3.14 and 3.14.0 compare equal."""
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)), b + (0,) * (width - len(b))


def admits(version: tuple[int, ...], specifier: str) -> bool:
    """Whether a version satisfies a requires-python specifier.

    Args:
        version: The version, such as (3, 14).
        specifier: The specifier, such as ">=3.14,<4" or "==3.14.*".

    Returns:
        True when every clause is satisfied.

    Raises:
        CheckError: If a clause is not one of the operators PEP 440 defines for this check.
    """
    for clause in specifier.split(","):
        match = CLAUSE.fullmatch(clause)
        if not match:
            raise CheckError(f"requires-python clause {clause.strip()!r} is not understood")
        op, text = match.groups()
        wildcard = text.endswith(".*")
        bound = parse_version(text[:-2] if wildcard else text)
        if op in ("==", "!=") and wildcard:
            prefix = version[: len(bound)] == bound
            if prefix != (op == "=="):
                return False
            continue
        if op == "~=":
            if len(bound) < 2:
                raise CheckError(f"requires-python clause {clause.strip()!r} needs two parts")
            head = bound[:-1]
            if version[: len(head)] != head or not compare(version, bound, ">="):
                return False
            continue
        if not compare(version, bound, op):
            return False
    return True


def compare(version: tuple[int, ...], bound: tuple[int, ...], op: str) -> bool:
    """Compare two versions with a PEP 440 operator, padding the shorter with zeros."""
    a, b = pad(version, bound)
    return {
        ">=": a >= b,
        ">": a > b,
        "<=": a <= b,
        "<": a < b,
        "==": a == b,
        "!=": a != b,
    }[op]


def expected_version(root: Path) -> str:
    """The major and minor version .python-version names.

    Raises:
        CheckError: If the file is missing or does not hold major.minor.
    """
    path = root / VERSION_FILE
    if not path.is_file():
        raise CheckError(f"no {VERSION_FILE}; write the Python version, such as 3.14")
    version = path.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+", version):
        raise CheckError(f"{VERSION_FILE} must hold a major and minor version, such as 3.14")
    return version


def load_config(root: Path) -> dict:
    """The [python] table of devtools.toml, checked; empty when the repository has none.

    Raises:
        CheckError: If devtools.toml is not TOML, or the table has an unknown key or a bad value.
    """
    path = root / CONFIG
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as f:
            config = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise CheckError(f"{CONFIG} is not valid TOML: {e}") from None
    table = config.get("python", {})
    if not isinstance(table, dict):
        raise CheckError(f"[python] in {CONFIG} must be a table")
    unknown = sorted(set(table) - TABLE_KEYS)
    if unknown:
        raise CheckError(f"[python] in {CONFIG} has unknown keys: {', '.join(unknown)}")
    for key in TABLE_KEYS:
        value = table.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise CheckError(f"[python] {key} in {CONFIG} must be a list of paths")
    ci = config.get("ci", {})
    if not isinstance(ci, dict):
        raise CheckError(f"[ci] in {CONFIG} must be a table")
    return {"ci_python": ci.get("python"), **table}


def dockerfile_problems(root: Path, path: str, version: str) -> list[str]:
    """Python base images in one Dockerfile that are not the version, or none at all."""
    file = root / path
    if not file.is_file():
        return [f"{path} is listed in [python] dockerfiles but does not exist"]
    names = []
    for line in file.read_text(encoding="utf-8").splitlines():
        tokens = line.split()
        if not tokens or tokens[0].upper() != "FROM":
            continue
        rest = [t for t in tokens[1:] if not t.startswith("--")]
        if not rest:
            continue
        image = PYTHON_IMAGE.search(rest[0])
        if image:
            names.append(image.group(1))
    if not names:
        return [f"{path} names no python base image; expected python:{version}"]
    problems = []
    for tag in names:
        found = PYTHON_TAG.fullmatch(tag)
        shown = found.group(1) if found else tag
        if not found or shown != version:
            problems.append(f"{path} builds on python:{shown}, not {version}")
    return problems


def pyproject_problems(root: Path, path: str, version: str) -> list[str]:
    """Whether a package's requires-python admits the version."""
    file = root / path
    if not file.is_file():
        return [f"{path} is listed in [python] pyprojects but does not exist"]
    try:
        with file.open("rb") as f:
            specifier = tomllib.load(f).get("project", {}).get("requires-python")
    except tomllib.TOMLDecodeError as e:
        return [f"{path} is not valid TOML: {e}"]
    if specifier is None or specifier == "":
        return [f"{path} sets no requires-python"]
    if not isinstance(specifier, str):
        return [f"{path} requires-python must be a string"]
    try:
        admitted = admits(parse_version(version), specifier)
    except CheckError as e:
        return [f"{path}: {e}"]
    if not admitted:
        return [f"{path} requires-python {specifier!r} does not admit {version}"]
    return []


def workflow_problems(root: Path, version: str) -> list[str]:
    """Literal python-version values in the workflows that are not the version."""
    problems = []
    directory = root / WORKFLOWS
    if not directory.is_dir():
        return problems
    for file in sorted(directory.glob("*.y*ml")):
        text = file.read_text(encoding="utf-8")
        for match in WORKFLOW_VERSION.finditer(text):
            value = match.group(1).strip("'\"")
            if not value or "${{" in value:
                continue
            if value != version:
                line = text.count("\n", 0, match.start()) + 1
                problems.append(
                    f"{file.relative_to(root).as_posix()}:{line} sets python-version {value!r}, "
                    f"not {version}; read {VERSION_FILE} with python-version-file"
                )
    return problems


def checks(root: Path) -> list[str]:
    """Every disagreement in the repository, one line each; empty when it agrees.

    Raises:
        CheckError: If the repository's own configuration cannot be read.
    """
    version = expected_version(root)
    config = load_config(root)
    problems = []
    if config.get("ci_python") not in (None, version):
        problems.append(f"[ci] python in {CONFIG} is {config['ci_python']!r}, not {version}")
    for path in config.get("dockerfiles", []):
        problems += dockerfile_problems(root, path, version)
    for path in config.get("pyprojects", []):
        problems += pyproject_problems(root, path, version)
    problems += workflow_problems(root, version)
    return problems


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point; see the module docstring."""
    if argv:
        print("check-python: takes no arguments", file=sys.stderr)
        return 1
    try:
        problems = checks(Path.cwd())
        version = expected_version(Path.cwd())
    except CheckError as e:
        print(f"check-python: {e}", file=sys.stderr)
        return 1
    for problem in problems:
        print(f"check-python: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"check-python: Python {version} agrees across the repository")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
