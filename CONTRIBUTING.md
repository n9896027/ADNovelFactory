# Contributing

Thanks for helping improve ADNovelFactory.

## Development setup

1. Use macOS 14+, Swift 5.9+, and Python 3.9+.
2. Fork the repository and create a focused branch.
3. Keep real manuscripts, API keys, provider logs, and `~/ADNovelFactory` data out of commits.
4. Preserve compatibility with existing project artifacts unless the pull request includes an explicit migration.
5. Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Required checks

```bash
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
python3 scripts/check_repository.py
tests/run_swift_smoke_tests.sh
python3 tests/run_local_regression.py
swift build -c debug
bash -n build.sh scripts/mlx_server.sh tests/run_swift_smoke_tests.sh
```

Tests must not call paid APIs. Use the hidden `regression` provider and temporary project directories for deterministic fixtures.

## Pull requests

- Create a focused branch such as `agent/<topic>` or `feature/<topic>`; do not push directly to `main`.
- Open a Draft PR until local and remote checks have completed.
- Explain the user-visible behavior and persisted-file impact.
- Add regression coverage for scheduler, Gate, audit, export, or migration changes.
- Keep unrelated formatting and generated artifacts out of the diff.
- Never weaken a blocking quality or structure Gate merely to make a test pass.
- Resolve review conversations and update the branch from `main` before merge.

By submitting a contribution, you agree that it is licensed under Apache-2.0.
