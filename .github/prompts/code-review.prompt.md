# Code Review Checklist

Use this checklist when reviewing pull requests in any repository.

## General

- [ ] PR targets the correct branch (`stage` for features, `main` for hotfixes).
- [ ] Description clearly explains what changed and why.
- [ ] `CHANGELOG.md` updated under `[Unreleased]`.
- [ ] No unrelated changes or leftover debug code.

## .NET Code

- [ ] Interfaces use the `I` prefix.
- [ ] Services are registered as **Singleton** in DI.
- [ ] Serialization uses **Newtonsoft.Json**, not `System.Text.Json`.
- [ ] Logging uses `AppLogHelper.LogCustomInfo` / `LogCustomError` with `trackingId`.
- [ ] Errors are caught, logged with tracking ID, and added to the `Errors` list.
- [ ] Every operation generates and propagates a `trackingId`.

## GitHub Actions Workflows

- [ ] Reusable workflows use `workflow_call` trigger.
- [ ] Third-party actions pinned to a major version tag (e.g., `actions/checkout@v4`).
- [ ] Secrets are passed via `secrets:` block — nothing hardcoded.
- [ ] Workflow file names use lowercase kebab-case.
- [ ] README updated with usage examples and input/output tables for new or changed workflows.

## Testing

- [ ] All existing tests pass.
- [ ] New tests added for new functionality.
- [ ] Code coverage is acceptable on new code.
