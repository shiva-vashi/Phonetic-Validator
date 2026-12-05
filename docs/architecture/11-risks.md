---
title: Risks and Technical Debt
section: arc42-11
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 11 Risks

# 11. Risks and Technical Debt

## Technical risks

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| LLM misclassifies a Sanskrit word as English/other | Word silently skipped | Medium | Verdict tied to prompt hash; stress test groups (`must_use`); `skipped` words recorded in `.meta.json` with reason. |
| LLM picks a wrong candidate | Wrong pronunciation | Medium | Pick keeps the candidate's own confidence; only `high` overwrites; review file. |
| Wrong word enters the learned list | Bias in later runs | Low | `learned` counts as `medium`, never as agreement; hidden from the picker. |
| Model or Ollama version changes answers | Non-reproducible runs | Medium | Caches keep old answers; delete entries to re-ask deliberately. |
| Dictionary URL moves | `--build-dicts` fails | Low | URLs in `config.json`; existing `.txt` files are reused. |
| `core/events.py` drifts from YouTube Automation | Broken Kibana fields | Low | `test_logging.py` checks fields against the shared index template. |
| English name also a dictionary headword | Wrongly "Sanskritized" | Medium | LLM origin check (ADR-011). |

## Technical debt

| Item | Location | Note |
|---|---|---|
| Stale package description | `pyproject.toml` | Says "as IPA"; output is respellings. |
| Design notes describe an unbuilt plan | [`docs/history/design-notes.md`](../history/design-notes.md) | Marked historical; IPA output, Wiktionary resolver, `cache/`, `lang: hindi` were not built. |
| `ollama` not declared | `pyproject.toml` | Optional, installed by hand. Consider an `llm` extra. |
| Copied events module | `core/events.py` | Manual sync with YouTube Automation. |
| No CI | — | Tests run only locally and in `release.py`. |
| Stale build output | `build/lib/` | Leftover copy of the package on disk (gitignored); can mislead searches. |

## Known issues

- `--word` shows candidates without the LLM, so its answer can differ from a full run.
- The `input` and `folder` candidates have no IAST, so they are never learned.
- Changing `llm.think` does not re-ask cached answers.
