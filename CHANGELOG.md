# Changelog

All notable changes to devtools are recorded here. Releases are tagged `vX.Y.Z`, and `v1` moves
to the latest `v1.x.y`.

## Unreleased

## 1.10.2 — 2026-12-02

## 1.10.1 — 2026-12-02

### Added

- `UV` names the uv command the fetcher uses when no `python3` reads TOML.

### Fixed

- `make venv` recreates a virtualenv that was made from another installation's Python, or that has
  no pip, instead of keeping it because its version matches. "Uv's Python" is the directory uv
  reports, so a CI runner, which keeps uv's Python elsewhere, keeps its own virtualenv.

## 1.10.0 — 2026-12-02

### Added

- `make/python.mk`: `make venv` builds `.venv` with uv from the version `.python-version` names,
  recreating it when it names another version or its interpreter no longer runs, and
  `make check-python` checks the Dockerfiles, `requires-python` and CI agree with that version.
  Included by `devtools.mk` when listed in `[fetch] files`, with `bin/python-venv.sh` and
  `bin/check-python.py`.
- `bin/check-python.py`, a `python` check for `[lint] checks`.
- `[ci]` reads `.python-version` for its default Python; `[ci] python` still overrides it.
- The fetcher reads `devtools.toml` with uv's managed Python when no `python3` reads TOML, so a
  machine with no Python can fetch. `DEVTOOLS_BOOTSTRAP_PYTHON` names its version.

## 1.9.0 — 2026-11-30

### Changed

- An image built for several platforms is built once per platform, each on a native runner
  (`ubuntu-24.04` for `linux/amd64`, `ubuntu-24.04-arm` for `linux/arm64`), instead of emulating
  arm64 under QEMU, and the platform images are merged into one manifest list under the tags.
  Platforms without a native runner still build under QEMU. An image naming no platforms is built
  as before.

## 1.8.1 — 2026-11-29

### Fixed

- The generated `dependabot.yml` lists each update's majors group first and gives its own group
  no update types, so the group takes every update but the majors. A widened version range has no
  semver type, so it matched neither group and arrived as a pull request of its own, one per
  package and directory.

## 1.8.0 — 2026-11-25

### Added

- `[ci] platforms`, and `platforms` on a `[[ci.image]]`: the platforms an image is built for,
  such as `["linux/amd64", "linux/arm64"]`. Platforms other than the runner's own are built under
  QEMU emulation. Without them, an image is built for the runner's own platform.

## 1.7.0 — 2026-11-17

### Added

- `[[dependabot.update]] majors`: `"hold"` (the default) sends majors to a `-majors` group for a
  hand migration; `"merge"` sends them to a `-majors-auto` group, merged once its checks pass.
- `devtools-check.py` requires each `[npm]` directory's `package.json` to decide under
  `allowScripts` for every package in its lockfile with an install script.

### Changed

- GitHub Actions majors go to an `actions-majors-auto` group, merged once their checks pass,
  rather than waiting for a hand migration.

## 1.6.0 — 2026-11-17

### Changed

- The generated `dependabot.yml` sends each update's majors to a group of their own, named after
  its group with `-majors` added, so a major needing a migration no longer holds back the minor
  and patch releases grouped with it. `[[dependabot.update]] update_types` names what the main
  group takes (minor and patch by default) and must list only `major`, `minor` and `patch`.

## 1.5.0 — 2026-11-16

### Added

- `bin/npm-ci.sh`, which installs each `[npm]` directory's packages from its lockfile through the
  registry npm reaches, and `make/npm.mk`, with the `node-modules` and `lockfile` targets.
- `[codecov] fixes`, path rewrites written into the generated `codecov.yml`.
- `devtools-check.py` refuses `npm install` in the Makefile of a repository with an `[npm]` table,
  and a `make/npm.mk` fetched without the scripts it runs.

## 1.4.1 — 2026-11-06

### Added

- `[[dependabot.update]] directories`, one grouped pull request over several directories.

## 1.4.0 — 2026-11-06

### Added

- `.github/workflows/pages-deploy.yml`, which builds a site and deploys it to GitHub Pages, with
  `bin/pages-artifact.sh` archiving it.
- `bin/devtools-check.py`, with `make devtools-check`, `make devtools-fix` and a `devtools` lint
  check: the vendored fetcher, `.github/dependabot.yml` and `codecov.yml` (both generated from
  devtools.toml) and the ruff configuration, in step with devtools.
- `frontend-config/`, the `@jmerhar/frontend-config` npm package, released on its own
  `frontend-config-vX.Y.Z` tags by `.github/workflows/publish-frontend-config.yml`.

## 1.3.1 — 2026-11-06

### Fixed

- `ci.py` refuses a URL with a password in a suite's commands or env, which GitHub masks and so
  drops the plan carrying it; a setup command can write such a value to `$GITHUB_ENV` instead.

## 1.3.0 — 2026-11-06

### Added

- `.github/workflows/python-docker-app.yml`, a reusable workflow that runs the suites and builds
  the images a repository declares in devtools.toml's `[ci]` section, gates on coverage, and
  publishes a version tag's GitHub release; planned by `bin/ci.py`.
- `.github/workflows/tag-release.yml`, the GitHub release on its own.
- `lint.sh` checks the versions against the tag `RELEASE_TAG` names, when it is set.

## 1.2.0 — 2026-11-02

### Added

- `[openapi] defaults_optional = false` generates fields with defaults as required, for a
  frontend that reads them as a response does.

## 1.1.0 — 2026-11-02

### Added

- `bin/lint.sh`, which runs the checks `[lint]` lists and the repository's own commands.
- `bin/lockfile.sh` and `bin/check-lockfile.sh`, for any number of npm directories; the check
  compares URLs as a literal prefix and also covers every lockfile git tracks.
- `bin/version.py`, `bin/release.sh` and `bin/github-release.sh`, with the manifests, images and
  release title in devtools.toml, and development versions such as `1.2.0.dev0`.
- `bin/openapi.sh` and `bin/export-openapi.py`, which builds the app through a callable the
  repository names.
- `bin/test-bruno.sh`, `bin/app-icons.sh` and `bin/inspect.sh`.

## 1.0.1 — 2026-11-02

### Changed

- `config/ruff.toml` also ignores import order (I001) in Alembic's generated migrations, which
  ruff sorts differently when the config sits beside the local `alembic/` directory.

## 1.0.0 — 2026-11-02

### Added

- `fetch/devtools-fetch.sh`: the fetcher each repository vendors as `bin/devtools-fetch.sh`. It
  downloads the files `devtools.toml` lists at a pinned ref, and the coverage tooling from
  jmerhar/coverage, into `.devtools/`, keeping the copy on disk when a download fails.
- `bin/devtools-config.py`: prints one setting from `devtools.toml` for the fetched scripts.
- `make/devtools.mk`: `help`, `devtools-update` and `coverage-tooling`.
- `config/ruff.toml`: the shared ruff rules.
- `bin/ci-ruff.sh`, `bin/check-compose.sh` and `bin/dev.sh`.
