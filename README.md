# devtools

Shared build and CI tooling: the scripts, Makefile targets and config presets that a repository
would otherwise carry its own copy of. Nothing here is part of a running application; it runs in
CI and on a developer's machine.

A repository commits one file from here, the fetcher, and declares in `devtools.toml` what to
fetch. Everything else is downloaded into a gitignored `.devtools/` at a pinned ref, so a fix made
here reaches every repository on its next fetch: every CI run, and locally whenever
`devtools.toml` changes or `make devtools-update` runs.

## Adopting it

**1. Vendor the fetcher** as `bin/devtools-fetch.sh`, unchanged:

```sh
curl -fsSL -o bin/devtools-fetch.sh \
  https://raw.githubusercontent.com/jmerhar/devtools/v1/fetch/devtools-fetch.sh
chmod +x bin/devtools-fetch.sh
```

**2. Declare what to fetch** in `devtools.toml` at the repository root:

```toml
[fetch]
ref = "v1"
files = [
  "make/devtools.mk",
  "config/ruff.toml",
  "bin/ci-ruff.sh",
  "bin/check-compose.sh",
]
coverage = true   # coverage-report.py and run-kcov.sh from jmerhar/coverage at its own v1

# Settings for the fetched scripts; each script's section below names what it reads.
[compose]
stacks = [["docker-compose.yml"], ["docker-compose.yml", "docker-compose.build.yml"]]
```

Each file keeps its path under `.devtools/`, so `make/devtools.mk` lands at
`.devtools/make/devtools.mk`. `bin/devtools-config.py`, which the scripts read their settings
through, comes along whenever any file is listed. `.devtools/` writes its own `.gitignore`, so it
needs no entry in the repository's.

**3. Include the shared targets** at the top of the Makefile:

```make
.DEFAULT_GOAL := help
include .devtools/make/devtools.mk
.devtools/make/devtools.mk: devtools.toml bin/devtools-fetch.sh
	bin/devtools-fetch.sh
```

make fetches the tooling on the first run and whenever `devtools.toml` changes;
`make devtools-update` fetches it again. A failed fetch stops make, and the next make tries again.
(make 3.81 first warns that the included file does not exist yet.)

**4. Fetch in CI** before any step that uses `.devtools/`:

```yaml
- run: bin/devtools-fetch.sh
```

## The fetcher

`bin/devtools-fetch.sh` reads the `[fetch]` table and downloads each file from
`raw.githubusercontent.com` at `ref`.

- Each download goes to a temporary name first and is moved into place, so an interrupted
  transfer never replaces a good copy.
- When the network fails, the copy already on disk is kept with a warning, so a local run works
  offline.
- Any other failure fails the run, after the remaining files have been tried: a file with no copy
  on disk, or one the server does not have, which means a wrong ref or path.
- `ref`, `files` and `coverage` are the only keys. A path must stay inside `.devtools/`, and a ref
  must be a plain git ref.

Run it from the repository root; it needs `curl` and Python 3.11 or newer, for `tomllib`.
`DEVTOOLS_URL` and `COVERAGE_URL` override where it fetches from, and `DEVTOOLS_FETCH_RETRIES`
(default 2) and `DEVTOOLS_FETCH_TIMEOUT` (seconds per attempt, default 60) how hard it tries.

## Shared Makefile targets

`make/devtools.mk` provides:

| Target | Does |
|---|---|
| `help` | lists the targets whose rule line ends in a `## description`, in `##@ Heading` sections |
| `devtools-update` | runs the fetcher |
| `devtools-check` | runs `devtools-check.py` |
| `devtools-fix` | writes `.github/dependabot.yml` and `codecov.yml` as generated |
| `coverage-tooling` | the same; refreshes the coverage tooling before a coverage run |

It also sets `COVERAGE_TOOLING` to `.devtools/coverage`, for a repository's own coverage target:

```make
coverage: coverage-tooling
	bash $(COVERAGE_TOOLING)/run-kcov.sh
	python3 $(COVERAGE_TOOLING)/coverage-report.py --gate
```

`make/npm.mk`, included when `[fetch] files` lists it along with `bin/npm-ci.sh`,
`bin/lockfile.sh` and `bin/check-lockfile.sh`, adds two targets for the directories `[npm] dirs`
lists:

| Target | Does |
|---|---|
| `node-modules` | runs `npm-ci.sh`; a repository's own `install` target runs `$(MAKE) node-modules` |
| `lockfile` | runs `lockfile.sh` |

The repository keeps its own `test`, `lint`, `check`, `dev`, `build` and `deploy` targets.

## Scripts

Every script acts on the current directory, so run it from the repository root, as make and CI
do. Each one's header documents its settings in full; the commands it drives can be replaced
through the environment (`DOCKER`, `NPM`, `NPX`, `RUFF`, `GH` and so on).

| Script | Does | Reads from `devtools.toml` |
|---|---|---|
| `bin/lint.sh` | runs the listed checks and extra commands, reporting every failure | `[lint] checks`, `extra`, `ruff` |
| `bin/ci-ruff.sh` | `ruff check` and `ruff format --check` over the repository | — |
| `bin/check-compose.sh` | `docker compose config -q` for each stack | `[compose] stacks`: lists of files passed together with `-f` |
| `bin/check-lockfile.sh` | checks every npm lockfile resolves only to the public registry | `[npm] dirs`, plus every tracked `package-lock.json` |
| `bin/npm-ci.sh` | runs `npm ci` in each npm directory through the registry npm reaches outside the project | `[npm] dirs` |
| `bin/lockfile.sh` | regenerates lockfiles in a Linux node container, rewriting proxy URLs to the public registry | `[npm] dirs`, `node_image` |
| `bin/version.py` | checks, sets and prints the release version across manifests, the compose file and `CHANGELOG.md` | `[version] pyprojects`, `npm`, `images`, `compose` |
| `bin/release.sh` | cuts a release on main: version, dated changelog, commit and tag | `[release] title`, `note` |
| `bin/github-release.sh` | creates a pushed tag's GitHub release from its changelog section | `[release] title` |
| `bin/openapi.sh` | exports the OpenAPI schema and generates TypeScript types with a pinned generator | `[openapi] schema`, `types`, `python`, `defaults_optional` |
| `bin/export-openapi.py` | prints the app's schema, sorted and with its version fixed | `[openapi] app`: a `module:callable` building the app |
| `bin/test-bruno.sh` | runs a Bruno collection against the repository's fixture server | `[bruno]` |
| `bin/app-icons.sh` | renders the home-screen icons from an SVG | `[icons] svg`, `out`, `background` |
| `bin/inspect.sh` | runs IntelliJ IDEA's inspections offline | `[inspect] ignore` |
| `bin/dev.sh` | `docker compose up --build` with hot reload, handing compose the registry npm reaches as `NPM_REGISTRY` unless the environment or `.env` sets it | `[dev] compose_files`: a list of files |
| `bin/ci.py` | plans the jobs of `python-docker-app.yml` and carries their coverage reports | `[ci]` |
| `bin/pages-artifact.sh` | archives a built site for GitHub Pages, keeping its hidden files | — |
| `bin/devtools-check.py` | checks the fetcher and the generated files are in step, and writes them | `[check]`, `[dependabot]`, `[codecov]` |
| `bin/devtools-config.py` | prints one setting, for the scripts above | — |

Some scripts run another beside them, which must be listed in `[fetch] files` too:
`lockfile.sh` runs `check-lockfile.sh`, `release.sh` and `github-release.sh` run `version.py`,
`openapi.sh` runs `export-openapi.py`, and `lint.sh` runs the script of each check it lists. Each
names a missing one before doing anything.

## CI workflows

**`python-docker-app.yml`** runs a repository's CI from the `[ci]` section of its
`devtools.toml`: each suite as its own job, a coverage job over the suites that keep reports, the
images once everything is green, and a version tag's GitHub release. The repository's workflow
only calls it:

```yaml
on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:
    branches: [main]
  workflow_dispatch: {}

jobs:
  ci:
    uses: jmerhar/devtools/.github/workflows/python-docker-app.yml@v1
    permissions:
      contents: write
      packages: write
      statuses: write
    secrets: inherit
```

The suites and images are declared in `devtools.toml`:

```toml
[ci]
junit = ["backend/junit/*.xml"]

[[ci.suite]]
name = "backend"
python = true
install = 'pip install -e "backend[test]"'
run = "bin/test-backend.sh -v --junitxml=junit/backend.xml --cov=myapp --cov-report=json"
env = { PYTHON = "python" }
coverage = ["backend/coverage.json", "backend/junit"]

[[ci.suite]]
name = "lint"
python = true
install = "pip install ruff"
run = ".devtools/bin/lint.sh"
env = { RUFF = "ruff" }

[[ci.image]]
image = "ghcr.io/jmerhar/myapp"
```

`bin/ci.py`'s docstring lists every key, with its default. Each suite's commands run in the
repository root after the shared tooling is fetched, with `RELEASE_TAG` set to the version tag
being built (empty otherwise) and `CI_COMMIT` to the commit under test. Images are pushed only
from the default branch and from tags; a pull request or another branch builds them without
pushing. An image with `paths` is built only when one of them, its Dockerfile, `devtools.toml` or
a workflow changed; a manual run builds them all. An image that names platforms, in `[ci] platforms`
or its own `platforms`, such as `["linux/amd64", "linux/arm64"]`, gets one build per platform, each
on the runner that builds it natively: `linux/amd64` on `ubuntu-24.04` and `linux/arm64` on
`ubuntu-24.04-arm` (free for public repositories, and needs arm runner access for private ones).
The platform images are merged into one manifest list under the image's tags. A platform with no
native runner is built under QEMU emulation on `ubuntu-24.04`. An image that names no platforms is
built once on `ubuntu-latest`. A repository with a `coverage.toml` must keep at least one suite's
coverage reports, so its gate always runs. The checks appear as
`ci / <suite name>`, which is what branch protection names. Add `bin/ci.py`, and `bin/version.py` with
`bin/github-release.sh` for releases, to `[fetch] files`. The `tooling` and `fetcher` inputs name
where the tooling is and the command that fetches it, for a repository that keeps its fetcher
somewhere other than `bin/devtools-fetch.sh`.

A repository with only Node or Python suites and no images uses the same workflow: its `[ci]`
section simply declares no `[[ci.image]]`.

**`tag-release.yml`** publishes a version tag's GitHub release, for a repository with no images to
build first.

**`pages-deploy.yml`** builds a site and deploys it to GitHub Pages, keeping its hidden files:

```yaml
jobs:
  pages:
    uses: jmerhar/devtools/.github/workflows/pages-deploy.yml@v1
    with:
      node: "24"
      install: npm ci
      build: npm run build
      path: dist
    permissions:
      contents: read
      pages: write
      id-token: write
```

Its inputs set up Node or Python, install, build, and name the directory the site is written to;
the build gets `GH_TOKEN`, for one that downloads release assets. `bin/pages-artifact.sh` must be in
`[fetch] files`.

## @jmerhar/frontend-config

`frontend-config/` is an npm package of frontend presets: ESLint, a TypeScript base, Vite and
Vitest settings, and the `.npmrc` template; its README covers each. It is released apart from the
rest of devtools, with its own version and `frontend-config-vX.Y.Z` tags, which publish it to
npmjs from `.github/workflows/publish-frontend-config.yml`.

## Staying in step

`bin/devtools-check.py` (`make devtools-check`, or the `devtools` check in `[lint] checks`)
checks that a repository is in step with devtools:

- the vendored fetcher matches the one at the pinned ref (add `fetch/devtools-fetch.sh` to
  `[fetch] files` so there is a copy to compare with);
- `.github/dependabot.yml` is what the `[dependabot]` table generates: GitHub Actions, then each
  `[[dependabot.update]]`, with a 3-day cooldown that exempts `jigkit` and `@jmerhar/*`. Each
  update's majors arrive as one weekly pull request, and everything else, version ranges widened
  in a `pyproject.toml` included, as another:
  a `-majors` group to migrate by hand, or, with `majors = "merge"` (the default for GitHub
  Actions), a `-majors-auto` group that is merged once its checks pass. Security updates are not
  grouped;
- `codecov.yml` is what `coverage.toml` and the `[codecov]` table generate: informational, and
  one carried-forward flag per suite, with any path `fixes`;
- the ruff configuration extends the shared base;
- with an `[npm]` table, no Makefile line runs `npm install`, which writes the registry it
  reaches into the lockfile, and `make/npm.mk` comes with the scripts it runs;
- with an `[npm]` table, each directory's `package.json` decides under `allowScripts`, `false` or
  `true`, for every package in its lockfile with an install script, so a new one stops for review
  instead of running code on every install.

`make devtools-fix` writes the two generated files. The script's docstring lists every setting.

## Python

A repository declares its Python version once, in `.python-version` at its root, as major and
minor, such as `3.14`. `make/python.mk` builds the virtualenv from it and checks the rest of the
repository agrees; it is fetched by listing `make/python.mk`, `bin/python-venv.sh` and
`bin/check-python.py` in `[fetch] files`, and `make` includes it as it includes `devtools.mk`:

| Target | Does |
|---|---|
| `venv` | creates `.venv` with uv, from the version `.python-version` names; recreates it when it names another version or its interpreter no longer runs |
| `check-python` | checks the Dockerfiles listed in `[python] dockerfiles`, the `requires-python` of the packages listed in `[python] pyprojects`, `[ci] python` and every `python-version` in `.github/workflows` agree with `.python-version` |

A repository's install target depends on `venv` (`install: venv`). The recipes that run Python name
the virtualenv's interpreter, and the fetched scripts run with `.venv/bin` first on `PATH`, so `python3`
in them is the virtualenv's. The make targets that run Python use `DEVTOOLS_PYTHON`, which
`make/python.mk` sets to the virtualenv's interpreter once it exists. Adding `python` to
`[lint] checks` runs `check-python` in `make lint`.

```toml
[python]
dockerfiles = ["Dockerfile"]
pyprojects = ["backend/pyproject.toml"]
```

`bin/python-venv.sh` keeps an existing `.venv` only when its `pyvenv.cfg` records `version_info` naming
the version, its `home` is uv's own Python, it has pip, and its interpreter runs. Anything else is
recreated, including a virtualenv made by `python -m venv` or from Homebrew's Python. A symbolic link, or a directory with no `pyvenv.cfg`, is
refused and left alone, because recreating a virtualenv clears the directory it names. Each suite's Python in the CI workflow is the one
`.python-version` names, unless `[ci] python` overrides it.

### uv

uv installs the interpreters, so no Python on the machine is needed. Install uv with
`brew install uv` or the standalone installer (`curl -LsSf https://astral.sh/uv/install.sh | sh`);
either is a single binary that does not depend on Python. The config reader that `bin/devtools-fetch.sh`
runs uses the first `python3` that reads TOML, and otherwise uv's managed Python at
`DEVTOOLS_BOOTSTRAP_PYTHON` (default 3.14), so a fresh clone fetches on a machine with no Python.

### Upgrading a repository's Python

1. Branch from `main`.
2. Change `.python-version`.
3. Change the Dockerfile's base image (`FROM python:X.Y`) and any `python-version` in CI, or
   point CI at `.python-version` with `python-version-file`.
4. Run `make venv` and `make check` on the laptop. `check-python` accepts `requires-python` as
   long as it admits the new version, so the requirement can lag the file.
5. Run the container tests, if the repository has any.
6. Deploy and watch the first run.
7. Only once every dependency is confirmed on the new version, raise `requires-python` to match,
   and run `make check-python` again.

## Config presets

**`config/ruff.toml`** holds the shared ruff rules: line length 100, Python 3.14, the rule sets
`E F W I B C4 UP ARG SIM`, unused-argument checks off under `tests/` and `test/`, and line-length
and import-order checks off in Alembic's generated migrations. A repository's `ruff.toml` extends it:

```toml
extend = ".devtools/config/ruff.toml"

[lint.isort]
known-first-party = ["myapp"]
```

## Versioning

Tags are semver, `vX.Y.Z`, and `v1` moves to the latest `v1.x.y`. A repository pins `v1` and
picks up fixes on its next fetch; a breaking change goes to `v2`.

## Developing

`make install` creates the virtualenv; `tooling/frontend-config.sh` installs the package's own
Node dependencies when they are missing. bats and ShellCheck come from Homebrew
(`brew install bats-core shellcheck`), and actionlint runs in its container, so lint needs
Docker. `make check` runs ShellCheck, ruff, actionlint, both suites and the coverage gates in
`coverage.toml`: the bats suites under kcov for the shell, and pytest under coverage.py for the
Python. kcov runs locally when it can trace with a modern bash, and in the coverage repository's
pinned container otherwise. CI runs the same suites through this repository's own
`python-docker-app.yml`, so every change to the workflow is exercised before it is released.

## License

MIT
