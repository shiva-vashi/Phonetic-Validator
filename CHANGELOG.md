# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Fix a wrong word guidance** in the README, with links to the spelling and respelling data files and the usage guide.

### Changed
- **CI moved to the shared workflows** ([shiva-vashi/shared-workflows](https://github.com/shiva-vashi/shared-workflows),
  pinned `@v1`): Enforce Branch Rule, Workflow Lint (actionlint), CodeQL, Dependency Review, Version Bump,
  Dependabot Auto-Merge, Create Pull Request and Pull Request Body are now short callers. Build and Test and Create
  Release stay local: the shared Build and Test needs ruff, strict mypy and pytest-cov, and the shared release
  doesn't build or attach the wheel that `scripts/install_release.py` installs. No dependency audit, as there are
  no runtime dependencies. Every PR into `main` must now raise `[project].version`; it is 1.0.5. Required checks
  renamed: `Source must be stage` → `branch-rule / Source must be stage`; new `version-bump / Version bumped`
  ([deployment](docs/operations/deployment.md)).
- **Logs moved to `D:/Work/Meta data/Phonetic-Validator/Logs`** (from `D:/Work/App Logs/...`): `log_dir` in
  `config.local.example.json` and this machine's `config.local.json`, under Metrics-Nest's new `APP_LOGS_ROOT`
  ([monitoring](docs/operations/monitoring.md)). The existing logs and `tasks.json` moved with it.
- **Development moved to [uv](https://docs.astral.sh/uv/):** `uv sync` sets up `.venv` (package plus the
  `dev` group: pytest, coverage) as pinned by the new `uv.lock`; `uv sync --extra llm` adds `ollama` (new
  `llm` extra). The `dev` extra became a `[dependency-groups]` group, so `pip install -e ".[dev]"` no longer
  pulls pytest. CI installs with `uv sync --locked` and builds the release wheel with `uv build`; the release
  workflow and `scripts/release.py` refresh `uv.lock` on a version bump and `scripts/release.py` tests with
  `uv run pytest` and builds with `uv build`. Dependabot now updates `uv.lock`. The build backend is still
  setuptools, so the wheel is unchanged, and other apps still install it with pip.
- **The packages folder moved to `D:\Work\.Python Custom Pkgs`** (was `D:\Work\cuustom pkgs`): the
  default of `scripts/release.py` and `scripts/install_release.py` when neither `--out`/`--dir` nor
  `PIP_FIND_LINKS` is given, and the docs. Set `PIP_FIND_LINKS` to `file:///D:/Work/.Python%20Custom%20Pkgs`.

### Added
- **Stress test as an ActionHub task:** `python main.py --stress` runs `scripts/stress_lookup.py` as a
  logged, recorded task that takes the run lock (like validate), so ActionHub can start it. Its inputs are the
  script's options: `--passes`, `--min-confidence`, `--words`, `--words-file` and `--results-dir` (the script's
  `--out`). It needs a checkout: the wheel has no `scripts/`, so without it the run fails with a
  `stress.missing` ERROR (`error.code` `stress_missing`, exit 1). Task inputs can now be integers, fixed choices
  (`enum`) and lists. ActionHub sees the run start and finish, with no per-word progress
  ([API reference](docs/reference/api-reference.md#actionhub), [testing](docs/guides/testing.md)).
- **ActionHub onboarding:** the shared task portal can run every task (`validate`, `learn`, `build-dicts`, `word`,
  `status`). The tasks and their inputs are declared once in `src/phonetic_validator/tasks.py`, which the CLI's
  argparse options are now built from; `python main.py --write-task-manifest` (new) generates
  `task-manifest.json` from it. Started by ActionHub, a run uses `ACTIONHUB_RUN_ID` as its run ID and writes
  progress events (run, each word, progress, warnings and errors) to `ACTIONHUB_EVENTS_FILE`; without it nothing
  changes. The contract's schemas and checks are copied into `contract/actionhub/`, and
  `tests/test_actionhub_contract.py` checks the manifest, every task's command line and the events. New dev
  dependencies: `jsonschema`, `rfc3339-validator` ([API reference](docs/reference/api-reference.md#actionhub)).
- **Community files:** a pull request template, with a `## Checks` section the shared Pull Request Body workflow
  fills. The code of conduct (Contributor Covenant 2.1) and security policy come from the organization's
  [`.github` repository](https://github.com/shiva-vashi/.github); `CONTRIBUTING.md` links them.
- **Issue forms** in `.github/ISSUE_TEMPLATE/`: Wrong pronunciation, Bug report and Feature request; blank
  issues are off and the docs are linked. `CONTRIBUTING.md` says how to report issues and where to find
  `good first issue` tasks.

### Fixed
- **ActionHub runs now have the LLM:** the manifest's run command is `uv run --extra llm python main.py`
  (was `uv run python main.py`). Without the `llm` extra the environment could lack `ollama`, so a validate (or
  stress) run started from ActionHub skipped the LLM steps with only a warning
  ([API reference](docs/reference/api-reference.md#actionhub)).
- **Docs versions:** the README version badge now follows the latest GitHub release instead of being
  hard-coded (it still said 1.0.3), and `docs/INDEX.md` says 1.0.4.

## [1.0.4] - 2026-12-08

### Added
- **Every task is recorded** in `<log_dir>/tasks.json` (ported from Project-Rudra): each command (`validate`,
  `learn`, `build-dicts`, `word`) and each process that calls `lookup()`, with run ID, command, input, PID,
  status (`running`, `done`, `failed`, `crashed`, `busy`, `abandoned`), times, exit code and counts.
  `python main.py --status` lists them. Only one validate run goes at a time; a second one exits with code 3.
  New setting `task_history_keep` (200).
- **Every step is logged**: `steps.build`, `input.read`, `outputs.write`, and per word `step.manual` /
  `step.confirmed` / `step.sources` / `step.llm_source` / `step.score` / `step.pick` (DEBUG, with the word's
  `trace.id`; a skipped step says why). `--word` and `--learn` send `word.candidates` and `learn.from_output`.
  Every word sends an event for every step, even after a manual override, a confirmed section or an English
  verdict ends it early; `step.learn` says whether each word was learned. `step.llm_source` and `step.pick` say
  where the answer came from (`answer_from`: `llm`, `cache`, `repaired`, `cache_rejected`, `llm_failed`, …).
  `source.load` records what each source and LLM cache loaded (a missing dictionary index is a WARNING);
  `sources.drop_copies` the folder files skipped as copies of the input; `outputs.write` the files written.
  LLM failures are named events (`llm_source.failed`, `llm_source.rejected`, `picker.failed`, `picker.invalid`)
  with the word's `trace.id`.
  A validate run's batch is made before the sources load, so `source.load`, `steps.build`, `input.read`,
  `sources.drop_copies` and the stats line carry its `batch_id` and the input file as `channel`, like the rest of
  the run.
- **Failures no longer pass silently**: a validate with no input or a missing input file is a logged run
  (`input.missing` ERROR, exit 1, task `failed`); a `lookup()` that raises sends `lookup.failed` (ERROR), counts as
  `failed` and ends the session `failed`; a task found still running after its process died sends
  `task.abandoned` under the dead task's own `run_id`. Warnings are counted in `run.finish`, `session.finish` and
  `tasks.json`. Every command and library session logs the settings it uses as `config.load`.
- **Library `lookup()` calls are logged** in this package's own files (`phonetic-validator-lookup-<pid>.log` and
  `-events.jsonl` in `log_dir`), one `lookup.result` event per word, with `session.start` / `session.finish`.
  Nothing goes to the calling app's handlers or log folder; the app logs its own side. The caller is named in
  `app.channel` and the task (`PhoneticLookup(client=...)`, default: its script's folder, e.g. `Project-Rudra`),
  and a process's lookups share one `bat-lookup-…` batch ID.
- **Fuller event payloads**, using only fields Metrics-Nest's index template maps: `ollama.chat` now carries
  token counts and speed (`app.llm.prompt_tokens`, `completion_tokens`, `tokens_per_sec`), the endpoint
  (`url.full`, `http.*`), and `response_chars`, `reasoning_chars`, `load_ms`, `think`, `prompt_version`.
  `dictionary.build` carries its download URL, status and sizes. `item.result` / `lookup.result` add `origin` and
  `llm_reason`; the step, `run.start`, `task.start`, `input.read` and `outputs.write` events carry more detail
  (candidates with their sources, the LLM's reasons, pid, cwd, package version, sizes). No event drops metadata.
- `config.local.example.json`: the template for the git-ignored `config.local.json`, with this machine's
  `log_dir`. Copy it to `config.local.json`.
- `tests/data/index-template.json`: a copy of Metrics-Nest's index template, so the field-mapping test runs.
- `scripts/install_release.py [version]`: downloads a GitHub release's wheel into the packages folder and
  installs it on this machine.

### Changed
- Ctrl+C now exits with 130 and records the task as `interrupted` (`run.interrupted` event), not as a crash
  (exit 2). `--status` no longer marks dead tasks `abandoned` itself: it shows them, and the next task records
  and logs them.
- `service.name` is now `Phonetic-Validator` (the repo name), as Metrics-Nest's dashboards expect; it was
  `phonetic-validator`.
- On this machine `log_dir` is `D:/Work/App Logs/Phonetic-Validator/Logs` (git-ignored `config.local.json`),
  next to Project-Rudra's, where Metrics-Nest's Filebeat reads it.
- The log files always keep DEBUG events; the console shows them with `-v` as before.
- `run.finish` of a validate run fits the 10 metadata slots: `pending` (always 0 there) is left out, so
  `exit_code` is no longer dropped.
- `--word` is now a logged run.
- `data/manual_overrides.json`: "Mahatmyam" locked to `Mah-haath-tee-um` (corrected by ear; was `Maa-haatm-yum`).
- `README.md`: version badge 1.0.3, command table (incl. `--learn`), installing a GitHub release, `.github/`
  in the project structure.

## [1.0.3] - 2026-12-05

### Added
- Arc42 / C4 / Diátaxis documentation set under `docs/` (architecture, guides, reference, operations, diagrams).
- `CHANGELOG.md`, `CONTRIBUTING.md`, `docs/INDEX.md`.
- Documentation and unit-test prompts in `.github/prompts/`.
- GitHub Actions from Project-Rudra: build-and-test (pytest, coverage gate 75% in `.coveragerc`, PR result
  comments), enforce-branch-rule (PRs into `main` only from `stage`), and the Create Release workflow,
  which bumps `pyproject.toml`, moves the `[Unreleased]` notes to the version's section, tags, and
  attaches the built wheel to the GitHub release.
- `scripts/release.py set X.Y.Z`: writes a version and its CHANGELOG section (used by the release workflow).
- Dependabot: one grouped pip and GitHub Actions update every two months, targeting `stage`.
- Repo-level `CLAUDE.md`.

### Changed
- `README.md` rewritten with quick start and documentation links.
- LLM caches updated.
- Old docs reorganized: `PIPELINE.md` → `docs/reference/pipeline.md`, `PACKAGING.md` →
  `docs/operations/packaging.md`, `DESIGN.md` and `translations.md` → `docs/history/`.

### Removed
- `docs/Phonetic Validator — Complete Documentation.md` (replaced by the new documentation set).
- `docs/ARCHITECTURE.md`, `USAGE.md`, `DEVELOPMENT.md`, `LOGGING.md` (content merged into the new set).

## [1.0.2] - 2026-12-05

### Changed
- LLM source prompt updated.

### Fixed
- Assorted fixes alongside the prompt update.

## [1.0.1] - 2026-12-04

### Fixed
- Familiar Sanskrit names are kept out of the `english` origin class.

## [1.0.1a] - 2026-12-04

### Fixed
- LLM steps no longer raise confidence on their own: the LLM picker keeps the chosen candidate's confidence.

## [1.0.0] - 2026-12-04

### Added
- Word-by-word pipeline: manual overrides, confirmed sections, sources, LLM source, scoring, LLM picker, outputs.
- Sources: `known`, `learned`, `dictionary` (Monier-Williams, Apte), `rule`, `folder`, `input`, `llm`.
- Learned list (`data/learned_iast.json`) and `--learn`.
- Library API `phonetic_validator.lookup()` and `PhoneticLookup`.
- ECS logging shared with YouTube Automation; exit codes 0 / 1 / 2.
- Wheel packaging, `scripts/release.py`, MIT license.
- Golden-file tests and the real-LLM stress test.

### Changed
- Layered refactor (`core`, `ops`, `sources`, `phonetics`, `services`, `utilities`) with a composition root.

[Unreleased]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.4...HEAD
[1.0.4]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.1a...v1.0.1
[1.0.1a]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.0...v1.0.1a
[1.0.0]: https://github.com/shiva-vashi/Phonetic-Validator/releases/tag/v1.0.0
