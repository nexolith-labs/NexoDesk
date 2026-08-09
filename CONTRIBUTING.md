# Contributing to NexoDesk

Thank you for helping improve NexoDesk. The project is experimental and its interfaces may change.

## Before contributing

- Search existing issues and discussions before opening a new proposal.
- Report vulnerabilities privately by following [SECURITY.md](SECURITY.md).
- Keep examples synthetic and free of personal or confidential information.

## Changes

Create a focused branch from an up-to-date `master` branch. Keep commits small, explain what and
why in the pull request, and add tests for changed behavior. Do not commit credentials, `.env`
files, generated dependency directories, build output, or production data.

Install and verify the project with:

```bash
uv sync --extra dev
npm --prefix web ci
uv run ruff format --check .
uv run ruff check .
uv run mypy src simulator
uv run pytest -m "not postgres"
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

All changes are expected to pass the repository's required checks before merge.

By contributing, you agree that your contributions are licensed under the Apache License 2.0.
