"""Tests for bin/check-python.py: the Python version a repository declares, and what must agree."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "check-python.py"
spec = importlib.util.spec_from_file_location("check_python", SCRIPT)
assert spec and spec.loader
check = importlib.util.module_from_spec(spec)
sys.modules["check_python"] = check
spec.loader.exec_module(check)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository that agrees: 3.14 everywhere it is declared."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".python-version").write_text("3.14\n", encoding="utf-8")
    return tmp_path


def write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


class TestSpecifiers:
    @pytest.mark.parametrize(
        ("version", "specifier", "admitted"),
        [
            ((3, 14), ">=3.14", True),
            ((3, 15), ">=3.14", True),
            ((3, 13), ">=3.14", False),
            ((3, 14), ">3.14", False),
            ((3, 14), "<3.15", True),
            ((3, 15), "<3.15", False),
            ((3, 14), "<=3.14", True),
            ((3, 14), "==3.14", True),
            ((3, 14), "==3.14.0", True),
            ((3, 14), "!=3.14", False),
            ((3, 14), "==3.*", True),
            ((3, 14), "==3.14.*", True),
            ((3, 15), "==3.14.*", False),
            ((3, 15), "!=3.14.*", True),
            ((3, 14), "~=3.14", True),
            ((3, 13), "~=3.14", False),
            ((4, 0), "~=3.14", False),
            ((3, 14), ">=3.13,<3.15", True),
            ((3, 15), ">=3.13,<3.15", False),
        ],
    )
    def test_admits(self, version, specifier, admitted):
        assert check.admits(version, specifier) is admitted

    @pytest.mark.parametrize("specifier", [">=3.14 ,", "===3.14", "3.14", "~=3", "~ 3.14"])
    def test_refuses_a_specifier_it_does_not_understand(self, specifier):
        with pytest.raises(check.CheckError, match="not understood|needs two parts"):
            check.admits((3, 14), specifier)


class TestPythonVersion:
    def test_reads_major_and_minor(self, repo):
        assert check.expected_version(repo) == "3.14"

    @pytest.mark.parametrize("text", ["3", "3.14.2", "python3.14", ""])
    def test_refuses_anything_but_major_and_minor(self, repo, text):
        (repo / ".python-version").write_text(text, encoding="utf-8")
        with pytest.raises(check.CheckError, match="must hold a major and minor version"):
            check.expected_version(repo)

    def test_refuses_a_missing_file(self, repo):
        (repo / ".python-version").unlink()
        with pytest.raises(check.CheckError, match="no .python-version"):
            check.expected_version(repo)


class TestDockerfiles:
    CONFIG = '[python]\ndockerfiles = ["Dockerfile"]\n'

    @pytest.mark.parametrize(
        "base",
        [
            "python:3.14",
            "python:3.14-slim",
            "python:3.14.10-slim-bookworm",
            "--platform=$BUILDPLATFORM python:3.14-slim",
        ],
    )
    def test_accepts_the_version_in_any_common_tag(self, repo, base):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", f"FROM {base} AS build\nRUN true\n")
        assert check.checks(repo) == []

    def test_reports_a_different_version_and_checks_every_stage(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM python:3.14 AS build\nFROM python:3.13-slim\n")
        assert check.checks(repo) == ["Dockerfile builds on python:3.13, not 3.14"]

    def test_reports_a_dockerfile_without_a_python_base(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM ghcr.io/x/base:1\n")
        assert check.checks(repo) == ["Dockerfile names no python base image; expected python:3.14"]

    def test_a_python_reference_outside_a_from_line_is_not_a_base(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM python:3.14\nRUN python:3.13\n")
        assert check.checks(repo) == []

    def test_a_python_image_from_any_registry_is_checked(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(
            repo,
            "Dockerfile",
            "FROM ghcr.io/acme/python:3.13 AS build\nFROM python:3.14 AS run\n",
        )
        assert check.checks(repo) == ["Dockerfile builds on python:3.13, not 3.14"]

    def test_a_lowercase_from_is_checked_too(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM python:3.14 AS build\nfrom python:3.13\n")
        assert check.checks(repo) == ["Dockerfile builds on python:3.13, not 3.14"]

    def test_a_digest_pinned_tag_is_the_version_it_names(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM python:3.14@sha256:" + "a" * 64 + "\n")
        assert check.checks(repo) == []

    def test_a_major_only_tag_is_not_the_version(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "Dockerfile", "FROM python:3\n")
        assert check.checks(repo) == ["Dockerfile builds on python:3, not 3.14"]

    def test_reports_a_listed_dockerfile_that_is_missing(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        assert check.checks(repo) == [
            "Dockerfile is listed in [python] dockerfiles but does not exist"
        ]


class TestPyprojects:
    CONFIG = '[python]\npyprojects = ["backend/pyproject.toml"]\n'

    def test_accepts_a_requirement_the_version_meets(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", '[project]\nrequires-python = ">=3.14"\n')
        assert check.checks(repo) == []

    def test_a_requirement_may_lag_a_raised_version(self, repo):
        # The procedure raises .python-version first and the requirement once dependencies follow.
        (repo / ".python-version").write_text("3.15\n", encoding="utf-8")
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", '[project]\nrequires-python = ">=3.14"\n')
        assert check.checks(repo) == []

    def test_reports_a_requirement_the_version_does_not_meet(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", '[project]\nrequires-python = ">=3.15"\n')
        assert check.checks(repo) == [
            "backend/pyproject.toml requires-python '>=3.15' does not admit 3.14"
        ]

    def test_reports_a_package_without_a_requirement(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", "[project]\nname = 'x'\n")
        assert check.checks(repo) == ["backend/pyproject.toml sets no requires-python"]

    @pytest.mark.parametrize("value", ['""', "3.14", "[]"])
    def test_reports_a_requires_python_that_is_not_a_specifier(self, repo, value):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", f"[project]\nrequires-python = {value}\n")
        [problem] = check.checks(repo)
        assert problem.startswith("backend/pyproject.toml ")

    def test_a_specifier_it_cannot_read_is_one_problem_not_a_crash(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", '[project]\nrequires-python = "~= 3"\n')
        assert check.checks(repo) == [
            "backend/pyproject.toml: requires-python clause '~= 3' needs two parts"
        ]

    def test_reports_a_pyproject_that_is_not_toml(self, repo):
        write(repo, "devtools.toml", self.CONFIG)
        write(repo, "backend/pyproject.toml", "[project\n")
        [problem] = check.checks(repo)
        assert problem.startswith("backend/pyproject.toml is not valid TOML")


class TestWorkflows:
    def test_accepts_a_file_read_and_an_expression(self, repo):
        write(repo, ".github/workflows/ci.yml", "      python-version-file: .python-version\n")
        write(
            repo,
            ".github/workflows/x.yml",
            '          python-version: "${{ needs.plan.outputs.python }}"\n',
        )
        assert check.checks(repo) == []

    @pytest.mark.parametrize(
        "line",
        [
            'python-version: "3.14"',
            "python-version: '3.14'",
            "python-version: 3.14  # the interface",
        ],
    )
    def test_accepts_a_literal_that_matches(self, repo, line):
        write(repo, ".github/workflows/ci.yml", f"      {line}\n")
        assert check.checks(repo) == []

    def test_reports_a_literal_that_differs_and_names_the_fix(self, repo):
        write(repo, ".github/workflows/ci.yml", '      python-version: "3.13"\n')
        [problem] = check.checks(repo)
        assert problem == (
            ".github/workflows/ci.yml:1 sets python-version '3.13', not 3.14; "
            "read .python-version with python-version-file"
        )

    def test_names_each_line_so_repeated_values_can_be_told_apart(self, repo):
        write(
            repo,
            ".github/workflows/ci.yml",
            'jobs:\n  a:\n    python-version: "3.13"\n  b:\n    python-version: "3.13"\n',
        )
        assert [p.split(" ")[0] for p in check.checks(repo)] == [
            ".github/workflows/ci.yml:3",
            ".github/workflows/ci.yml:5",
        ]

    def test_checks_a_matrix_list_item(self, repo):
        write(
            repo,
            ".github/workflows/ci.yml",
            '        include:\n          - python-version: "3.13"\n',
        )
        [problem] = check.checks(repo)
        assert problem.startswith(".github/workflows/ci.yml:2 sets python-version '3.13'")

    def test_a_key_with_no_value_is_not_a_version(self, repo):
        write(repo, ".github/workflows/ci.yml", "      python-version:\n        run: echo hi\n")
        assert check.checks(repo) == []

    def test_reports_a_matrix_of_versions(self, repo):
        write(repo, ".github/workflows/ci.yml", '      python-version: ["3.13", "3.14"]\n')
        assert len(check.checks(repo)) == 1


class TestCiSection:
    def test_reports_a_ci_python_that_differs(self, repo):
        write(repo, "devtools.toml", '[ci]\npython = "3.13"\n')
        assert check.checks(repo) == ["[ci] python in devtools.toml is '3.13', not 3.14"]

    def test_accepts_a_ci_python_that_matches_or_is_absent(self, repo):
        write(repo, "devtools.toml", '[ci]\npython = "3.14"\n')
        assert check.checks(repo) == []
        write(repo, "devtools.toml", "[ci]\njunit = []\n")
        assert check.checks(repo) == []


class TestConfig:
    def test_refuses_unknown_keys(self, repo):
        write(repo, "devtools.toml", '[python]\nversion = "3.14"\n')
        with pytest.raises(check.CheckError, match="has unknown keys: version"):
            check.checks(repo)

    def test_refuses_a_table_that_is_not_one(self, repo):
        write(repo, "devtools.toml", 'python = "3.14"\n')
        with pytest.raises(check.CheckError, match=r"\[python\] in devtools.toml must be a table"):
            check.checks(repo)

    def test_refuses_paths_that_are_not_a_list_of_strings(self, repo):
        write(repo, "devtools.toml", '[python]\ndockerfiles = "Dockerfile"\n')
        with pytest.raises(check.CheckError, match="must be a list of paths"):
            check.checks(repo)

    def test_refuses_a_ci_section_that_is_not_a_table(self, repo):
        write(repo, "devtools.toml", 'ci = "x"\n')
        with pytest.raises(check.CheckError, match=r"\[ci\] in devtools.toml must be a table"):
            check.checks(repo)

    def test_refuses_a_config_that_is_not_toml(self, repo):
        write(repo, "devtools.toml", "[python\n")
        with pytest.raises(check.CheckError, match="is not valid TOML"):
            check.checks(repo)

    def test_a_repository_without_devtools_toml_checks_only_the_version_file(self, repo):
        assert check.checks(repo) == []


class TestMain:
    def test_reports_each_problem_and_exits_1(self, repo, capsys):
        write(repo, "devtools.toml", '[python]\ndockerfiles = ["Dockerfile"]\n')
        write(repo, "Dockerfile", "FROM python:3.13\n")
        assert check.main([]) == 1
        assert capsys.readouterr().err == (
            "check-python: Dockerfile builds on python:3.13, not 3.14\n"
        )

    def test_agreeing_repository_exits_0(self, repo, capsys):
        assert check.main([]) == 0
        assert capsys.readouterr().out == "check-python: Python 3.14 agrees across the repository\n"

    def test_refuses_arguments(self, repo, capsys):
        assert check.main(["--fix"]) == 1
        assert "takes no arguments" in capsys.readouterr().err

    def test_a_configuration_error_is_one_line_and_exit_1(self, repo, capsys):
        (repo / ".python-version").unlink()
        assert check.main([]) == 1
        assert (
            capsys.readouterr().err
            == "check-python: no .python-version; write the Python version, such as 3.14\n"
        )
