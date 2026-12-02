# Contributing to RTgCalls

Thank you for your interest in contributing to RTgCalls!

## Development Setup

```bash
git clone https://github.com/TheAloneTeam/RTgCalls.git
cd RTgCalls
python3 -m pip install -e ".[dev,pyrogram,telethon]"
```

To build the C++17 `RTgCore` native extension:

```bash
python3 setup.py build_ext --inplace
```

To skip building the native extension and use the pure-Python fallback:

```bash
RTGCALLS_NO_NATIVE=1 python3 -m pip install -e .
```

## Running Tests & Linters

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
flake8 src tests examples benchmarks --max-line-length=110
```

If `native/tests/test_rtgcore.cpp` is modified, compile and run the C++ tests:

```bash
cmake -S native -B native/build
cmake --build native/build
ctest --test-dir native/build --output-on-failure
```

## Code Standards

- Keep Telegram client-specific code isolated in `src/rtgcalls/adapters/`.
- Never commit secrets, session strings, API hashes, or bot tokens.
- Never claim a feature or adapter is supported unless tests pass against it.

## Version Management & Automated Sync PRs

The single authoritative version is stored in [`VERSION`](VERSION) (currently `0.1.0`).

- Check that all configured metadata matches `VERSION`:
  ```bash
  python3 scripts/sync_version.py --check
  ```
- Synchronize configured metadata to match an explicitly updated `VERSION` (never auto-increments):
  ```bash
  python3 scripts/sync_version.py --write
  ```

### Required GitHub Repository Settings for Automated PRs

The `.github/workflows/version-sync-pr.yml` workflow opens or updates a Pull Request against `main` when `VERSION` changes on a feature branch:

1. **Settings → Actions → General → Workflow permissions**: Enable **Read and write permissions** and **Allow GitHub Actions to create and approve pull requests**.
2. **Settings → Branches → Branch protection rules (`main`)**: Require pull requests and status checks before merging. Because PRs created with `GITHUB_TOKEN` do not auto-approve or auto-merge, a maintainer must review and merge them manually.
3. **Immutable Releases**: Releases are never created automatically on CI runs; `.github/workflows/publish.yml` only publishes when a release tag `v<VERSION>` is explicitly published and matches `VERSION`.
