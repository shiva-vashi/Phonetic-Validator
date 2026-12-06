# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `scripts/install_release.py [version]`: downloads a GitHub release's wheel into the packages folder and
  installs it on this machine.

### Changed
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

[Unreleased]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.3...HEAD
[1.0.3]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.1a...v1.0.1
[1.0.1a]: https://github.com/shiva-vashi/Phonetic-Validator/compare/v1.0.0...v1.0.1a
[1.0.0]: https://github.com/shiva-vashi/Phonetic-Validator/releases/tag/v1.0.0
