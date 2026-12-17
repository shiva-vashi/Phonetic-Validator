# Contributing

Thanks for helping improve Phonetic Validator.

## Code of conduct

Be respectful and constructive. By taking part you agree to the [Code of Conduct](https://github.com/shiva-vashi/.github/blob/main/CODE_OF_CONDUCT.md)
(Contributor Covenant 2.1). Report security problems privately as described in the
[security policy](https://github.com/shiva-vashi/.github/blob/main/SECURITY.md),
not in a public issue.

## Development setup

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/).

```powershell
uv sync
```

```powershell
uv run python main.py --build-dicts
```

```powershell
uv run pytest
```

Changed a dependency in `pyproject.toml`? Run `uv lock` and commit `uv.lock` with it; CI installs with
`uv sync --locked` and fails on a stale lock.

Full walkthrough: [docs/guides/getting-started.md](docs/guides/getting-started.md).

## Reporting issues

Open an issue with one of the forms: **Wrong pronunciation** for a word that is respelled wrong, **Bug report**
for a command that fails, or **Feature request**.

New here? Pick an issue labelled
[`good first issue`](https://github.com/shiva-vashi/Phonetic-Validator/labels/good%20first%20issue) and say in a
comment that you are working on it.

## Pull request process

1. Branch from `main`.
2. Keep the change focused; follow the [code rules](docs/guides/development.md#code-rules).
3. Add or update tests. If output changes on purpose, regenerate the golden files and include the reviewed diff
   ([testing guide](docs/guides/testing.md#golden-files)).
4. If you changed `data/prompts/`, confidence rules or origin handling, run `python scripts/stress_lookup.py`
   and summarize the report in the PR.
5. Update the docs and the `[Unreleased]` section of `CHANGELOG.md`.
6. Open the PR with a summary and a test plan.

Releases are cut by the maintainer with `scripts/release.py`.

## Coding standards

- Python 3.11+, standard library only at runtime.
- Concrete classes are chosen only in `bootstrap.py`; depend on `core/protocols.py`.
- No `_`-prefixed functions or methods.
- Tunable data goes in `data/*.json`.
- JSON I/O through `utilities/files.py`; library errors wrapped in `core/exceptions.py` types.
- Default to no comments; add one only when the reason is non-obvious.
