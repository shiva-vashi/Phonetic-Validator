---
title: Documentation Home
version: 1.0.4
last_updated: 2026-12-17
---

# Phonetic Validator Documentation

Documentation for version 1.0.4. Structure follows [Arc42](https://arc42.org/),
[C4](https://c4model.com/) and [Diátaxis](https://diataxis.fr/).

## Start here

- New to the project? [Getting started](guides/getting-started.md), then [Usage](guides/usage.md)
- Want the big picture? [Introduction](architecture/01-introduction.md) → [Context](architecture/03-context.md)
- Calling it from code? [API reference](reference/api-reference.md)

## Architecture (Arc42)

| # | Document |
|---|---|
| 01 | [Introduction and goals](architecture/01-introduction.md) |
| 02 | [Constraints](architecture/02-constraints.md) |
| 03 | [Context](architecture/03-context.md) |
| 04 | [Solution strategy](architecture/04-solution-strategy.md) |
| 05 | [Building blocks](architecture/05-building-blocks.md) |
| 06 | [Runtime view](architecture/06-runtime-view.md) |
| 07 | [Deployment view](architecture/07-deployment-view.md) |
| 08 | [Cross-cutting concepts](architecture/08-cross-cutting.md) |
| 09 | [Decisions (ADRs)](architecture/09-decisions.md) |
| 10 | [Quality](architecture/10-quality.md) |
| 11 | [Risks and technical debt](architecture/11-risks.md) |
| 12 | [Glossary](architecture/12-glossary.md) |

## Guides

| Guide | Type |
|---|---|
| [Getting started](guides/getting-started.md) | Tutorial |
| [Usage](guides/usage.md) | How-to |
| [Development](guides/development.md) | How-to |
| [Testing](guides/testing.md) | How-to |
| [Troubleshooting](guides/troubleshooting.md) | How-to |

## Reference

- [API reference (CLI and Python)](reference/api-reference.md)
- [ActionHub: the task manifest and progress events](reference/api-reference.md#actionhub)
- [Data models and file formats](reference/data-models.md)
- [Configuration](reference/configuration.md)
- [Error codes](reference/error-codes.md)
- [Pipeline steps, sources and outputs in detail](reference/pipeline.md)

## Operations

- [Deployment and releases](operations/deployment.md)
- [Runbook](operations/runbook.md)
- [Monitoring and logs](operations/monitoring.md)
- [Packaging, license and versioning](operations/packaging.md)

## Diagrams

- [C4 context](diagrams/c4-context.md) · [C4 containers](diagrams/c4-container.md) · [C4 components](diagrams/c4-components.md)
- [Sequences](diagrams/sequences.md) · [Flowcharts](diagrams/flowcharts.md)

## History and background

- [Original design notes](history/design-notes.md) — the plan before the build; partly superseded (see
  [ADR-003](architecture/09-decisions.md#adr-003-respellings-instead-of-ipa-as-output)), plus corrections confirmed by ear
- [Transliteration research](history/transliteration-research.md) — IAST, ITRANS, Harvard-Kyoto, SLP1 and Python libraries

## Project files

[README](../README.md) · [CHANGELOG](../CHANGELOG.md) · [CONTRIBUTING](../CONTRIBUTING.md) · [LICENSE](../LICENSE)
